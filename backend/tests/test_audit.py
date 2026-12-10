# ruff: noqa: F811  # pytest 夹具通过导入注册，测试参数同名属正常用法
"""审计日志查询（03 #28）：权限、筛选、排序、分页与详情。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.core.audit import build_log
from app.core.enums import AuditAction, ResourceType, UserRole
from app.models.audit_log import AuditLog
from tests.registration_support import (  # noqa: F401
    application,
    client,
    export_session_factory,
    registration_store,
    registration_uow,
)

API = "/api/v1"


def put_audit(
    store,
    *,
    actor=None,
    action: AuditAction | str = AuditAction.EVENT_UPDATE,
    resource_type: ResourceType | str = ResourceType.EVENT,
    resource_id: UUID | None = None,
    summary: str | None = "测试审计",
    detail: dict | None = None,
    request_id: str | None = "req-000001",
    created_at: datetime | None = None,
    actor_role: str | None = None,
) -> AuditLog:
    log = build_log(
        actor_id=actor.id if actor is not None else None,
        actor_role=actor.role if actor is not None else (actor_role or "system"),
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        summary=summary,
        detail=detail,
        ip="127.0.0.1",
        request_id=request_id,
    )
    log.id = uuid4()
    log.created_at = created_at or datetime.now(UTC)
    store.audit_logs.append(log)
    return log


async def test_audit_list_requires_admin(
    client, registration_store, participant, organizer, auth_header
) -> None:
    assert (await client.get(f"{API}/audit-logs")).status_code == 401

    for user in (participant, organizer):
        response = await client.get(
            f"{API}/audit-logs", headers=auth_header(user)
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_audit_list_default_order_and_full_shape(
    client, registration_store, admin, organizer, auth_header
) -> None:
    early = put_audit(
        registration_store,
        actor=organizer,
        action=AuditAction.EVENT_PUBLISH,
        resource_id=uuid4(),
        detail={"from": "draft", "to": "published"},
        request_id="req-early",
        created_at=datetime(2026, 1, 1, 2, 0, tzinfo=UTC),
    )
    late = put_audit(
        registration_store,
        actor=admin,
        action=AuditAction.USER_UPDATE,
        resource_type=ResourceType.USER,
        resource_id=uuid4(),
        request_id="req-late",
        created_at=datetime(2026, 1, 1, 3, 0, tzinfo=UTC),
    )

    response = await client.get(f"{API}/audit-logs", headers=auth_header(admin))

    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["total"] == 2
    assert [item["id"] for item in body["data"]] == [str(late.id), str(early.id)]

    item = body["data"][1]
    assert item == {
        "id": str(early.id),
        "actor": {
            "id": str(organizer.id),
            "username": "organizer01",
            "display_name": "张组织",
        },
        "actor_role": "organizer",
        "action": "event.publish",
        "resource_type": "event",
        "resource_id": str(early.resource_id),
        "summary": "测试审计",
        "detail": {"from": "draft", "to": "published"},
        "ip": "127.0.0.1",
        "request_id": "req-early",
        "created_at": "2026-01-01T10:00:00+08:00",
    }


async def test_audit_list_sort_ascending(
    client, registration_store, admin, organizer, auth_header
) -> None:
    first = put_audit(
        registration_store,
        actor=admin,
        created_at=datetime(2026, 2, 1, 2, 0, tzinfo=UTC),
    )
    second = put_audit(
        registration_store,
        actor=organizer,
        created_at=datetime(2026, 2, 1, 3, 0, tzinfo=UTC),
    )

    response = await client.get(
        f"{API}/audit-logs?sort=created_at", headers=auth_header(admin)
    )

    assert [item["id"] for item in response.json()["data"]] == [
        str(first.id),
        str(second.id),
    ]


async def test_audit_list_filters(
    client, registration_store, admin, organizer, participant, auth_header
) -> None:
    event_id = uuid4()
    registration_id = uuid4()
    target = put_audit(
        registration_store,
        actor=organizer,
        action=AuditAction.REGISTRATION_CHECK_IN,
        resource_type=ResourceType.REGISTRATION,
        resource_id=registration_id,
        summary="签到",
        request_id="req-target",
        created_at=datetime(2026, 3, 1, 4, 0, tzinfo=UTC),
    )
    other = put_audit(
        registration_store,
        actor=admin,
        action=AuditAction.EVENT_UPDATE,
        resource_type=ResourceType.EVENT,
        resource_id=event_id,
        request_id="req-other",
        created_at=datetime(2026, 3, 1, 5, 0, tzinfo=UTC),
    )
    third = put_audit(
        registration_store,
        actor=participant,
        action=AuditAction.REGISTRATION_CREATE,
        resource_type=ResourceType.REGISTRATION,
        resource_id=uuid4(),
        request_id="req-third",
        created_at=datetime(2026, 3, 1, 6, 0, tzinfo=UTC),
    )
    assert other.id != third.id

    cases = (
        ({"q": "张组织"}, {str(target.id)}),
        ({"q": "organizer"}, {str(target.id)}),
        ({"actor_id": str(organizer.id)}, {str(target.id)}),
        ({"action": "registration.create"}, {str(third.id)}),
        (
            {"resource_type": "registration"},
            {str(target.id), str(third.id)},
        ),
        ({"resource_id": str(registration_id)}, {str(target.id)}),
        ({"request_id": "req-target"}, {str(target.id)}),
    )
    for params, expected in cases:
        response = await client.get(
            f"{API}/audit-logs", params=params, headers=auth_header(admin)
        )
        assert response.status_code == 200, params
        ids = {item["id"] for item in response.json()["data"]}
        assert ids == expected, params


async def test_audit_list_created_range_is_inclusive_and_timezone_aware(
    client, registration_store, admin, organizer, auth_header
) -> None:
    boundary = datetime(2026, 4, 1, 2, 0, tzinfo=UTC)
    put_audit(registration_store, actor=admin, created_at=boundary)
    put_audit(
        registration_store,
        actor=organizer,
        created_at=datetime(2026, 4, 1, 3, 0, tzinfo=UTC),
    )

    # 带时区：上海时间 10:00 对应 UTC 02:00，边界包含。
    from_param = await client.get(
        f"{API}/audit-logs",
        params={"created_from": "2026-04-01T10:00:00+08:00"},
        headers=auth_header(admin),
    )
    assert from_param.json()["meta"]["total"] == 2

    # 无时区按 Asia/Shanghai 解释。
    naive_param = await client.get(
        f"{API}/audit-logs",
        params={"created_from": "2026-04-01T11:00:00"},
        headers=auth_header(admin),
    )
    assert naive_param.json()["meta"]["total"] == 1

    to_param = await client.get(
        f"{API}/audit-logs",
        params={"created_to": "2026-04-01T10:00:00+08:00"},
        headers=auth_header(admin),
    )
    assert to_param.json()["meta"]["total"] == 1

    window = await client.get(
        f"{API}/audit-logs",
        params={
            "created_from": "2026-04-01T10:00:00+08:00",
            "created_to": "2026-04-01T11:00:00+08:00",
        },
        headers=auth_header(admin),
    )
    assert window.json()["meta"]["total"] == 2


async def test_audit_list_pagination(
    client, registration_store, admin, auth_header
) -> None:
    for hour in range(4):
        put_audit(
            registration_store,
            actor=admin,
            created_at=datetime(2026, 5, 1, hour, tzinfo=UTC),
        )

    response = await client.get(
        f"{API}/audit-logs?page=2&page_size=3", headers=auth_header(admin)
    )

    body = response.json()
    assert body["meta"] == {
        "page": 2,
        "page_size": 3,
        "total": 4,
        "total_pages": 2,
    }
    assert len(body["data"]) == 1


async def test_audit_list_invalid_filters_return_422(
    client, registration_store, admin, auth_header
) -> None:
    for params in (
        {"sort": "actor_id"},
        {"action": "registration.unknown"},
        {"resource_type": "unknown"},
        {"page": 0},
        {"page_size": 201},
    ):
        response = await client.get(
            f"{API}/audit-logs", params=params, headers=auth_header(admin)
        )
        assert response.status_code == 422, params
        assert response.json()["error"]["code"] == "VALIDATION_ERROR", params


async def test_audit_detail_and_missing(
    client, registration_store, admin, participant, auth_header
) -> None:
    log = put_audit(
        registration_store,
        actor=admin,
        action=AuditAction.REGISTRATION_EXPORT,
        resource_type=ResourceType.EVENT,
        resource_id=uuid4(),
        detail={"status": "active", "q": None, "rows": 2},
    )

    found = await client.get(
        f"{API}/audit-logs/{log.id}", headers=auth_header(admin)
    )
    assert found.status_code == 200
    assert found.json()["data"]["id"] == str(log.id)
    assert found.json()["data"]["detail"] == {
        "status": "active",
        "q": None,
        "rows": 2,
    }

    missing = await client.get(
        f"{API}/audit-logs/{uuid4()}", headers=auth_header(admin)
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    forbidden = await client.get(
        f"{API}/audit-logs/{log.id}", headers=auth_header(participant)
    )
    assert forbidden.status_code == 403


def test_audit_action_enum_covers_contract() -> None:
    """02 §5.5 的 action 取值域必须全部可查询。"""
    assert {action.value for action in AuditAction} == {
        "auth.login",
        "user.create",
        "user.update",
        "user.delete",
        "category.create",
        "category.update",
        "category.delete",
        "event.create",
        "event.update",
        "event.publish",
        "event.cancel",
        "event.finish",
        "event.transfer",
        "event.delete",
        "registration.create",
        "registration.cancel",
        "registration.check_in",
        "registration.export",
    }
    assert {item.value for item in ResourceType} == {
        "user",
        "category",
        "event",
        "registration",
        "auth",
    }
    # 确保测试中的角色常量与枚举同源。
    assert UserRole.ADMIN.value == "admin"
