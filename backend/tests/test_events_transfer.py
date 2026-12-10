# ruff: noqa: F811  # pytest 夹具通过导入注册，测试参数同名属正常用法
"""#31 组织者转移：权限、目标校验、同值 409 与审计。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.core.enums import EventStatus, UserRole, UserStatus
from tests.factories import make_user
from tests.test_events_support import (  # noqa: F401
    application,
    client,
    event_store,
    event_uow,
    make_event,
)


def _category(store, name: str = "培训"):
    return next(c for c in store.categories.values() if c.name == name)


def _put(store, event):
    store.events[event.id] = event
    return event


def _organizer(store, username: str = "organizer02", **kwargs):
    user = make_user(
        username=username,
        password="OrganizerPass123",
        role=kwargs.pop("role", UserRole.ORGANIZER),
        **kwargs,
    )
    store.users[user.id] = user
    return user


async def _transfer(client, event_id, organizer_id, user, auth_header):
    return await client.patch(
        f"/api/v1/admin/events/{event_id}/organizer",
        headers=auth_header(user),
        json={"organizer_id": str(organizer_id)},
    )


async def test_transfer_success_updates_event_and_audit(
    client, event_store, event_uow, admin, organizer, auth_header
) -> None:
    category = _category(event_store)
    target = _organizer(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    response = await _transfer(client, event.id, target.id, admin, auth_header)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["organizer"] == {"id": str(target.id), "display_name": "organizer02"}
    assert event.organizer_id == target.id
    assert event_uow.commit_calls == 1

    log = event_store.audit_logs[0]
    assert log.action == "event.transfer"
    assert log.resource_type == "event"
    assert log.resource_id == event.id
    assert log.actor_id == admin.id
    assert log.detail == {
        "organizer_id": {"from": str(organizer.id), "to": str(target.id)}
    }


async def test_transfer_allowed_for_any_non_deleted_status(
    client, event_store, admin, organizer, auth_header
) -> None:
    category = _category(event_store)
    for index, status in enumerate(
        (
            EventStatus.DRAFT,
            EventStatus.PUBLISHED,
            EventStatus.CANCELLED,
            EventStatus.FINISHED,
        )
    ):
        target = _organizer(event_store, username=f"transfer_target_{index}")
        event = _put(
            event_store,
            make_event(category=category, organizer=organizer, status=status),
        )

        response = await _transfer(client, event.id, target.id, admin, auth_header)

        assert response.status_code == 200, status
        assert response.json()["data"]["status"] == status.value
        assert response.json()["data"]["organizer"]["id"] == str(target.id)


async def test_transfer_rejects_same_organizer(
    client, event_store, event_uow, admin, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    response = await _transfer(client, event.id, organizer.id, admin, auth_header)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EVENT_ORGANIZER_UNCHANGED"
    assert event.organizer_id == organizer.id
    assert event_store.audit_logs == []
    assert event_uow.commit_calls == 0


async def test_transfer_missing_target_returns_organizer_invalid(
    client, event_store, admin, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    response = await _transfer(client, event.id, uuid4(), admin, auth_header)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "EVENT_ORGANIZER_INVALID"
    assert error["details"] == {"field": "organizer_id"}
    assert event.organizer_id == organizer.id


async def test_transfer_rejects_deleted_target(
    client, event_store, event_uow, admin, organizer, auth_header
) -> None:
    category = _category(event_store)
    deleted = _organizer(
        event_store, username="deleted_org", deleted_at=datetime.now(UTC)
    )
    event = _put(event_store, make_event(category=category, organizer=organizer))

    response = await _transfer(client, event.id, deleted.id, admin, auth_header)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "EVENT_ORGANIZER_INVALID"
    assert event_uow.commit_calls == 0


async def test_transfer_rejects_non_organizer_role(
    client, event_store, admin, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    # 参与者与管理员账号都不能成为活动组织者（03 #31）。
    for target in (participant, admin):
        response = await _transfer(client, event.id, target.id, admin, auth_header)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "EVENT_ORGANIZER_INVALID"


async def test_transfer_rejects_disabled_organizer(
    client, event_store, admin, organizer, auth_header
) -> None:
    category = _category(event_store)
    disabled = _organizer(
        event_store, username="disabled_org", status=UserStatus.DISABLED
    )
    event = _put(event_store, make_event(category=category, organizer=organizer))

    response = await _transfer(client, event.id, disabled.id, admin, auth_header)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "EVENT_ORGANIZER_INVALID"


async def test_transfer_requires_admin(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    target = _organizer(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    for actor in (organizer, participant):
        response = await _transfer(client, event.id, target.id, actor, auth_header)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"

    assert event.organizer_id == organizer.id


async def test_transfer_missing_or_deleted_event_returns_404(
    client, event_store, admin, organizer, auth_header
) -> None:
    category = _category(event_store)
    target = _organizer(event_store)
    deleted = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            deleted_at=datetime.now(UTC),
        ),
    )

    missing = await _transfer(client, uuid4(), target.id, admin, auth_header)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    soft_deleted = await _transfer(client, deleted.id, target.id, admin, auth_header)
    assert soft_deleted.status_code == 404
    assert soft_deleted.json()["error"]["code"] == "NOT_FOUND"


async def test_transfer_validates_body(
    client, event_store, admin, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    missing = await client.patch(
        f"/api/v1/admin/events/{event.id}/organizer",
        headers=auth_header(admin),
        json={},
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "VALIDATION_ERROR"

    invalid = await client.patch(
        f"/api/v1/admin/events/{event.id}/organizer",
        headers=auth_header(admin),
        json={"organizer_id": "not-a-uuid"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_transfer_moves_management_rights(
    client, event_store, admin, organizer, auth_header
) -> None:
    category = _category(event_store)
    target = _organizer(event_store, username="organizer07")
    event = _put(event_store, make_event(category=category, organizer=organizer))

    transferred = await _transfer(client, event.id, target.id, admin, auth_header)
    assert transferred.status_code == 200

    former = await client.patch(
        f"/api/v1/events/{event.id}",
        headers=auth_header(organizer),
        json={"title": "原组织者不应成功"},
    )
    assert former.status_code == 403

    current = await client.patch(
        f"/api/v1/events/{event.id}",
        headers=auth_header(target),
        json={"title": "新组织者修改"},
    )
    assert current.status_code == 200
    assert current.json()["data"]["title"] == "新组织者修改"
