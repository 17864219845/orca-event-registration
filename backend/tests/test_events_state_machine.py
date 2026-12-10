# ruff: noqa: F811  # pytest 夹具通过导入注册，测试参数同名属正常用法
"""活动状态机（02 §6.1 / 03 #18–#20）：合法与非法转换、时间前置条件、审计。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.core.enums import EventStatus, RegistrationStatus, UserRole
from tests.factories import make_user
from tests.test_events_support import (  # noqa: F401
    add_registration,
    application,
    client,
    event_store,
    event_uow,
    make_event,
    make_registration,
)

API = "/api/v1/events"


def _category(store, name: str = "培训"):
    return next(c for c in store.categories.values() if c.name == name)


def _put(store, event):
    store.events[event.id] = event
    return event


async def _post(client, event_id, action: str, user, auth_header, **kwargs):
    return await client.post(
        f"{API}/{event_id}/{action}", headers=auth_header(user), **kwargs
    )


# ------------------------------------------------------------------- 发布


async def test_publish_draft_success(
    client, event_store, event_uow, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    response = await _post(client, event.id, "publish", organizer, auth_header)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "published"
    assert data["published_at"] is not None
    assert data["registration_closed_reason"] is None
    assert data["registration_open"] is True
    log = event_store.audit_logs[0]
    assert log.action == "event.publish"
    assert log.detail["status"] == "published"
    assert event_uow.commit_calls == 1


async def test_publish_requires_draft_status(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    for status in (
        EventStatus.PUBLISHED,
        EventStatus.CANCELLED,
        EventStatus.FINISHED,
    ):
        event = _put(
            event_store,
            make_event(category=category, organizer=organizer, status=status),
        )

        response = await _post(client, event.id, "publish", organizer, auth_header)

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "EVENT_STATUS_INVALID"


async def test_publish_rejects_started_or_expired_deadline(
    client, event_store, event_uow, organizer, auth_header
) -> None:
    category = _category(event_store)
    now = datetime.now(UTC)
    started = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            start_at=now - timedelta(hours=1),
            end_at=now + timedelta(hours=1),
            registration_deadline=now - timedelta(hours=2),
        ),
    )
    expired = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            start_at=now + timedelta(hours=2),
            end_at=now + timedelta(hours=4),
            registration_deadline=now - timedelta(minutes=1),
        ),
    )

    started_response = await _post(
        client, started.id, "publish", organizer, auth_header
    )
    assert started_response.status_code == 422
    error = started_response.json()["error"]
    assert error["code"] == "EVENT_TIME_INVALID"
    assert error["details"]["fields"][0]["field"] == "start_at"

    expired_response = await _post(
        client, expired.id, "publish", organizer, auth_header
    )
    assert expired_response.status_code == 422
    error = expired_response.json()["error"]
    assert error["code"] == "EVENT_TIME_INVALID"
    assert error["details"]["fields"][0]["field"] == "registration_deadline"

    assert started.status == EventStatus.DRAFT
    assert expired.status == EventStatus.DRAFT
    assert event_store.audit_logs == []
    assert event_uow.commit_calls == 0


async def test_publish_rejects_inactive_category(
    client, event_store, organizer, auth_header
) -> None:
    inactive = _category(event_store, "历史分类")
    event = _put(event_store, make_event(category=inactive, organizer=organizer))

    response = await _post(client, event.id, "publish", organizer, auth_header)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CATEGORY_INACTIVE"
    assert event.status == EventStatus.DRAFT


async def test_publish_permissions(
    client, event_store, organizer, participant, admin, auth_header
) -> None:
    category = _category(event_store)
    other_organizer = make_user(
        username="organizer04",
        password="Organizer4Pass123",
        role=UserRole.ORGANIZER,
    )
    event_store.users[other_organizer.id] = other_organizer
    event = _put(event_store, make_event(category=category, organizer=other_organizer))

    forbidden = await _post(client, event.id, "publish", organizer, auth_header)
    assert forbidden.status_code == 403

    participant_response = await _post(
        client, event.id, "publish", participant, auth_header
    )
    assert participant_response.status_code == 403

    admin_response = await _post(client, event.id, "publish", admin, auth_header)
    assert admin_response.status_code == 200
    assert admin_response.json()["data"]["status"] == "published"


async def test_publish_missing_event_returns_404(
    client, organizer, auth_header
) -> None:
    response = await _post(client, uuid4(), "publish", organizer, auth_header)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


# ------------------------------------------------------------------- 取消


async def test_cancel_published_keeps_registrations(
    client, event_store, event_uow, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
        ),
    )
    registration = make_registration(event=event, user=participant)
    add_registration(event_store, registration)
    checked_in_registration = make_registration(
        event=event,
        user=make_user(username="checked01", password="CheckedPass123"),
        status=RegistrationStatus.CHECKED_IN,
    )
    add_registration(event_store, checked_in_registration)

    response = await client.post(
        f"{API}/{event.id}/cancel",
        headers=auth_header(organizer),
        json={"cancel_reason": "场地突发停电，活动取消"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "cancelled"
    assert data["cancel_reason"] == "场地突发停电，活动取消"
    assert data["cancelled_at"] is not None
    # 取消不改变任何报名记录（决策 D7）。
    assert registration.status == RegistrationStatus.REGISTERED
    assert registration.cancelled_at is None
    assert checked_in_registration.status == RegistrationStatus.CHECKED_IN
    assert checked_in_registration.cancelled_at is None
    assert data["active_count"] == 2

    log = event_store.audit_logs[0]
    assert log.action == "event.cancel"
    assert log.detail["cancel_reason"] == "场地突发停电，活动取消"
    assert event_uow.commit_calls == 1


async def test_cancel_only_from_published(
    client, event_store, event_uow, organizer, auth_header
) -> None:
    category = _category(event_store)
    for status in (EventStatus.DRAFT, EventStatus.CANCELLED, EventStatus.FINISHED):
        event = _put(
            event_store,
            make_event(category=category, organizer=organizer, status=status),
        )

        response = await client.post(
            f"{API}/{event.id}/cancel",
            headers=auth_header(organizer),
            json={"cancel_reason": "无效转换"},
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "EVENT_STATUS_INVALID"

    assert event_uow.commit_calls == 0


async def test_cancel_reason_validation(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
        ),
    )

    for payload in ({"cancel_reason": ""}, {"cancel_reason": "   "}, {}):
        response = await client.post(
            f"{API}/{event.id}/cancel",
            headers=auth_header(organizer),
            json=payload,
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    too_long = await client.post(
        f"{API}/{event.id}/cancel",
        headers=auth_header(organizer),
        json={"cancel_reason": "长" * 501},
    )
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "VALIDATION_ERROR"
    assert event.status == EventStatus.PUBLISHED


async def test_cancel_permissions(
    client, event_store, organizer, participant, admin, auth_header
) -> None:
    category = _category(event_store)
    other_organizer = make_user(
        username="organizer05",
        password="Organizer5Pass123",
        role=UserRole.ORGANIZER,
    )
    event_store.users[other_organizer.id] = other_organizer
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=other_organizer,
            status=EventStatus.PUBLISHED,
        ),
    )

    assert (
        await client.post(
            f"{API}/{event.id}/cancel",
            headers=auth_header(organizer),
            json={"cancel_reason": "越权"},
        )
    ).status_code == 403
    assert (
        await client.post(
            f"{API}/{event.id}/cancel",
            headers=auth_header(participant),
            json={"cancel_reason": "越权"},
        )
    ).status_code == 403

    admin_response = await client.post(
        f"{API}/{event.id}/cancel",
        headers=auth_header(admin),
        json={"cancel_reason": "管理员取消"},
    )
    assert admin_response.status_code == 200
    assert admin_response.json()["data"]["status"] == "cancelled"


# ------------------------------------------------------------------- 结束


async def test_finish_after_end_time_success(
    client, event_store, event_uow, organizer, auth_header
) -> None:
    category = _category(event_store)
    now = datetime.now(UTC)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            start_at=now - timedelta(hours=3),
            end_at=now - timedelta(hours=1),
            registration_deadline=now - timedelta(days=1),
        ),
    )

    response = await _post(client, event.id, "finish", organizer, auth_header)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "finished"
    assert data["finished_at"] is not None
    log = event_store.audit_logs[0]
    assert log.action == "event.finish"
    assert log.detail["status"] == "finished"
    assert event_uow.commit_calls == 1


async def test_finish_before_end_time_returns_not_finished(
    client, event_store, event_uow, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            start_at=datetime.now(UTC) + timedelta(hours=1),
            end_at=datetime.now(UTC) + timedelta(hours=3),
        ),
    )

    response = await _post(client, event.id, "finish", organizer, auth_header)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EVENT_NOT_FINISHED"
    assert event.status == EventStatus.PUBLISHED
    assert event_store.audit_logs == []
    assert event_uow.commit_calls == 0


async def test_finish_only_from_published(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    now = datetime.now(UTC)
    for status in (EventStatus.DRAFT, EventStatus.CANCELLED, EventStatus.FINISHED):
        event = _put(
            event_store,
            make_event(
                category=category,
                organizer=organizer,
                status=status,
                start_at=now - timedelta(hours=3),
                end_at=now - timedelta(hours=1),
            ),
        )

        response = await _post(client, event.id, "finish", organizer, auth_header)

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "EVENT_STATUS_INVALID"


async def test_finish_permissions_and_missing(
    client, event_store, organizer, participant, admin, auth_header
) -> None:
    category = _category(event_store)
    other_organizer = make_user(
        username="organizer06",
        password="Organizer6Pass123",
        role=UserRole.ORGANIZER,
    )
    event_store.users[other_organizer.id] = other_organizer
    now = datetime.now(UTC)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=other_organizer,
            status=EventStatus.PUBLISHED,
            start_at=now - timedelta(hours=3),
            end_at=now - timedelta(hours=1),
            registration_deadline=now - timedelta(days=1),
        ),
    )

    assert (
        await _post(client, event.id, "finish", organizer, auth_header)
    ).status_code == 403
    assert (
        await _post(client, event.id, "finish", participant, auth_header)
    ).status_code == 403
    assert (
        await _post(client, uuid4(), "finish", organizer, auth_header)
    ).status_code == 404

    admin_response = await _post(client, event.id, "finish", admin, auth_header)
    assert admin_response.status_code == 200
    assert admin_response.json()["data"]["status"] == "finished"
