"""用户管理接口测试（03 #4–#8）：权限矩阵、校验、审计与软删除。"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.core.enums import UserRole, UserStatus
from app.core.errors import ApiError, ErrorCode
from app.core.principal import Principal
from app.core.security import verify_password
from app.services.user_service import UserService
from tests.factories import make_user

API = "/api/v1/users"


async def test_list_requires_admin(client, participant, organizer, auth_header) -> None:
    for user in (participant, organizer):
        response = await client.get(API, headers=auth_header(user))
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_list_requires_authentication(client) -> None:
    response = await client.get(API)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_TOKEN_INVALID"


async def test_list_returns_paginated_users_without_password(
    client, admin, auth_header
) -> None:
    response = await client.get(API, headers=auth_header(admin))

    assert response.status_code == 200
    body = response.json()
    assert body["meta"] == {
        "page": 1,
        "page_size": 20,
        "total": 4,
        "total_pages": 1,
    }
    usernames = [item["username"] for item in body["data"]]
    assert usernames == ["admin", "disabled01", "organizer01", "participant01"]
    assert all("password" not in item for item in body["data"])


async def test_list_filters_by_role_status_and_query(
    client, admin, auth_header
) -> None:
    headers = auth_header(admin)

    by_role = await client.get(f"{API}?role=participant", headers=headers)
    assert by_role.status_code == 200
    assert {item["username"] for item in by_role.json()["data"]} == {
        "participant01",
        "disabled01",
    }

    by_status = await client.get(f"{API}?status=disabled", headers=headers)
    assert [item["username"] for item in by_status.json()["data"]] == ["disabled01"]

    by_query = await client.get(f"{API}?q=张", headers=headers)
    assert [item["username"] for item in by_query.json()["data"]] == ["organizer01"]

    via_username = await client.get(f"{API}?q=ADMIN", headers=headers)
    assert [item["username"] for item in via_username.json()["data"]] == ["admin"]


async def test_list_pagination_second_page(client, admin, auth_header) -> None:
    response = await client.get(
        f"{API}?page=2&page_size=2", headers=auth_header(admin)
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["username"] for item in body["data"]] == [
        "organizer01",
        "participant01",
    ]
    assert body["meta"]["total"] == 4
    assert body["meta"]["total_pages"] == 2


async def test_list_rejects_unknown_sort_field(client, admin, auth_header) -> None:
    response = await client.get(f"{API}?sort=password_hash", headers=auth_header(admin))

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["fields"][0]["field"] == "sort"


async def test_create_user_success_writes_audit_and_hashes_password(
    client, admin, auth_header, store, uow
) -> None:
    response = await client.post(
        API,
        headers=auth_header(admin),
        json={
            "username": "newuser",
            "display_name": "新用户",
            "role": "organizer",
            "password": "NewUserPass123",
            "email": "newuser@example.com",
        },
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["username"] == "newuser"
    assert data["role"] == "organizer"
    assert data["status"] == "active"
    assert data["email"] == "newuser@example.com"
    assert "password" not in data
    assert "password_hash" not in data

    created = next(u for u in store.users.values() if u.username == "newuser")
    assert created.password_hash != "NewUserPass123"
    assert verify_password("NewUserPass123", created.password_hash)
    assert uow.commit_calls == 1
    assert len(store.audit_logs) == 1
    log = store.audit_logs[0]
    assert log.action == "user.create"
    assert log.resource_id == created.id
    assert log.actor_id == admin.id
    assert "password" not in log.detail
    assert log.detail["role"] == "organizer"


async def test_create_user_duplicate_username_returns_409(
    client, admin, auth_header, store
) -> None:
    response = await client.post(
        API,
        headers=auth_header(admin),
        json={
            "username": "admin",
            "display_name": "冲突",
            "password": "DuplicatePass123",
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "USERNAME_TAKEN"
    assert store.audit_logs == []


async def test_create_user_duplicate_email_returns_409(
    client, admin, auth_header
) -> None:
    admin.email = "taken@example.com"

    response = await client.post(
        API,
        headers=auth_header(admin),
        json={
            "username": "emailclash",
            "display_name": "邮箱冲突",
            "password": "DuplicatePass123",
            "email": "taken@example.com",
        },
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "EMAIL_TAKEN"
    assert error["details"] == {"field": "email"}


async def test_create_user_weak_password_returns_422(
    client, admin, auth_header
) -> None:
    response = await client.post(
        API,
        headers=auth_header(admin),
        json={
            "username": "weakpass",
            "display_name": "弱密码",
            "password": "12345678",
        },
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["fields"][0]["field"] == "password"


async def test_create_user_invalid_username_returns_422(
    client, admin, auth_header
) -> None:
    response = await client.post(
        API,
        headers=auth_header(admin),
        json={
            "username": "a b",
            "display_name": "非法用户名",
            "password": "ValidPass123",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_get_user_detail_and_not_found(
    client, admin, auth_header, participant
) -> None:
    found = await client.get(
        f"{API}/{participant.id}", headers=auth_header(admin)
    )
    assert found.status_code == 200
    assert found.json()["data"]["username"] == "participant01"

    missing = await client.get(
        f"{API}/{uuid4()}", headers=auth_header(admin)
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


async def test_update_display_name_writes_audit(
    client, admin, auth_header, participant, store, uow
) -> None:
    response = await client.patch(
        f"{API}/{participant.id}",
        headers=auth_header(admin),
        json={"display_name": "新显示名"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["display_name"] == "新显示名"
    assert participant.display_name == "新显示名"
    assert uow.commit_calls == 1
    log = store.audit_logs[0]
    assert log.action == "user.update"
    assert log.detail == {"display_name": "新显示名"}


async def test_admin_cannot_disable_self(client, admin, auth_header) -> None:
    response = await client.patch(
        f"{API}/{admin.id}",
        headers=auth_header(admin),
        json={"status": "disabled"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "USER_SELF_OPERATION"
    assert admin.status == UserStatus.ACTIVE


async def test_last_active_admin_cannot_be_demoted(
    client, admin, auth_header
) -> None:
    response = await client.patch(
        f"{API}/{admin.id}",
        headers=auth_header(admin),
        json={"role": "organizer"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "USER_LAST_ADMIN"
    assert admin.role == UserRole.ADMIN


async def test_admin_can_be_demoted_when_another_admin_exists(
    client, admin, auth_header, store
) -> None:
    second = make_user(
        username="admin02",
        password="SecondAdminPass123",
        role=UserRole.ADMIN,
    )
    store.users[second.id] = second

    response = await client.patch(
        f"{API}/{admin.id}",
        headers=auth_header(admin),
        json={"role": "organizer"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["role"] == "organizer"


async def test_update_email_conflict_returns_409(
    client, admin, auth_header, participant
) -> None:
    admin.email = "taken@example.com"

    response = await client.patch(
        f"{API}/{participant.id}",
        headers=auth_header(admin),
        json={"email": "taken@example.com"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


async def test_update_rejects_username_field(
    client, admin, auth_header, participant
) -> None:
    response = await client.patch(
        f"{API}/{participant.id}",
        headers=auth_header(admin),
        json={"username": "renamed"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_update_rejects_explicit_null(
    client, admin, auth_header, participant
) -> None:
    response = await client.patch(
        f"{API}/{participant.id}",
        headers=auth_header(admin),
        json={"display_name": None},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_update_password_is_audited_without_plaintext(
    client, admin, auth_header, participant, store
) -> None:
    response = await client.patch(
        f"{API}/{participant.id}",
        headers=auth_header(admin),
        json={"password": "BrandNewPass123"},
    )

    assert response.status_code == 200
    assert verify_password("BrandNewPass123", participant.password_hash)
    log = store.audit_logs[0]
    assert log.detail == {"password": "changed"}
    assert "BrandNewPass123" not in str(log.detail)


async def test_update_missing_user_returns_404(client, admin, auth_header) -> None:
    response = await client.patch(
        f"{API}/{uuid4()}",
        headers=auth_header(admin),
        json={"display_name": "不存在"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_delete_soft_deletes_and_audits(
    client, admin, auth_header, participant, store, uow
) -> None:
    response = await client.delete(
        f"{API}/{participant.id}", headers=auth_header(admin)
    )

    assert response.status_code == 204
    assert response.content == b""
    assert participant.deleted_at is not None
    assert uow.commit_calls == 1
    log = store.audit_logs[0]
    assert log.action == "user.delete"
    assert log.resource_id == participant.id

    listed = await client.get(API, headers=auth_header(admin))
    assert "participant01" not in {
        item["username"] for item in listed.json()["data"]
    }


async def test_delete_self_returns_409(client, admin, auth_header) -> None:
    response = await client.delete(f"{API}/{admin.id}", headers=auth_header(admin))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "USER_SELF_OPERATION"


async def test_delete_user_in_use_returns_409(
    client, admin, auth_header, participant, store
) -> None:
    store.user_event_counts[participant.id] = 2
    store.user_active_registration_counts[participant.id] = 3

    response = await client.delete(
        f"{API}/{participant.id}", headers=auth_header(admin)
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "USER_IN_USE"
    assert error["details"] == {"events": 2, "registrations": 3}
    assert participant.deleted_at is None
    assert store.audit_logs == []


async def test_delete_last_admin_guard_in_service(uow, admin) -> None:
    """通过 API 时自删先触发；直接验证服务层兜底规则。"""

    ghost_admin = Principal(
        id=uuid4(),
        username="ghost-admin",
        display_name="Ghost",
        role=UserRole.ADMIN,
        status=UserStatus.ACTIVE,
    )

    with pytest.raises(ApiError) as raised:
        await UserService(uow).delete_user(admin.id, ghost_admin)

    assert raised.value.code == ErrorCode.USER_LAST_ADMIN
    assert admin.deleted_at is None


async def test_delete_missing_user_returns_404(client, admin, auth_header) -> None:
    response = await client.delete(
        f"{API}/{uuid4()}", headers=auth_header(admin)
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_write_operations_require_admin(
    client, participant, auth_header, store
) -> None:
    headers = auth_header(participant)
    other_id = next(iter(store.users))

    for method, path, payload in (
        (
            "post",
            API,
            {"username": "xyz", "display_name": "x", "password": "ValidPass123"},
        ),
        ("patch", f"{API}/{other_id}", {"display_name": "x"}),
        ("delete", f"{API}/{other_id}", None),
    ):
        response = await getattr(client, method)(
            path, headers=headers, **({"json": payload} if payload else {})
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_user_detail_serializes_timestamps_in_shanghai(
    client, admin, auth_header, participant
) -> None:
    response = await client.get(
        f"{API}/{participant.id}", headers=auth_header(admin)
    )

    assert response.status_code == 200
    assert response.json()["data"]["created_at"].endswith("+08:00")


async def test_deleted_user_not_visible(client, admin, auth_header, store) -> None:
    participant = make_user(username="ghost", password="GhostPass123")
    participant.deleted_at = participant.created_at
    store.users[participant.id] = participant

    response = await client.get(API, headers=auth_header(admin))
    assert response.status_code == 200
    assert "ghost" not in {item["username"] for item in response.json()["data"]}

    detail = await client.get(
        f"{API}/{participant.id}", headers=auth_header(admin)
    )
    assert detail.status_code == 404
