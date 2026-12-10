"""认证接口测试（03 #1–#3、§3）：成功、失败、限流、令牌语义。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.enums import UserRole
from app.core.security import create_refresh_token
from app.models.user import User
from tests.constants import ADMIN_PASSWORD, PARTICIPANT_PASSWORD


def _expired_access_token(user: User, secret: str) -> str:
    issued = datetime.now(UTC) - timedelta(hours=2)
    payload = {
        "sub": str(user.id),
        "role": user.role.value,
        "typ": "access",
        "iat": int(issued.timestamp()),
        "exp": int((issued + timedelta(minutes=1)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


async def test_login_success_returns_tokens_and_writes_audit(
    client, admin, store, uow
) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": ADMIN_PASSWORD},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["token_type"] == "bearer"
    assert data["expires_in"] == 30 * 60
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["user"]["username"] == "admin"
    assert "password" not in str(data["user"]).lower()

    assert admin.last_login_at is not None
    assert uow.commit_calls == 1
    assert len(store.audit_logs) == 1
    log = store.audit_logs[0]
    assert log.action == "auth.login"
    assert log.resource_type == "auth"
    assert log.actor_id == admin.id
    assert log.actor_role == "admin"
    assert log.request_id == response.headers["X-Request-Id"]
    assert log.ip  # 请求 IP 已记录


async def test_login_wrong_password_returns_uniform_401_without_audit(
    client, admin, store, uow
) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "WrongPass123"},
    )

    assert response.status_code == 401
    error = response.json()["error"]
    assert error["code"] == "AUTH_INVALID_CREDENTIALS"
    assert error["request_id"] == response.headers["X-Request-Id"]
    assert store.audit_logs == []
    assert uow.commit_calls == 0
    assert admin.last_login_at is None


async def test_login_unknown_user_returns_401(client, store) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"username": "nobody", "password": "WrongPass123"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    assert store.audit_logs == []


async def test_login_disabled_account_returns_403(client, disabled_user) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"username": disabled_user.username, "password": "DisabledPass123"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "AUTH_ACCOUNT_DISABLED"


async def test_login_soft_deleted_user_returns_401(
    client, participant, store
) -> None:
    participant.deleted_at = datetime.now(UTC)

    response = await client.post(
        "/api/v1/auth/login",
        json={"username": participant.username, "password": PARTICIPANT_PASSWORD},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    assert store.audit_logs == []


async def test_login_rate_limited_after_five_failures(client) -> None:
    for _ in range(5):
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "WrongPass123"},
        )
        assert response.status_code == 401

    blocked = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "WrongPass123"},
    )

    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    retry_after = blocked.headers["Retry-After"]
    assert retry_after.isdigit() and int(retry_after) >= 1


async def test_login_success_resets_rate_limit_counter(client) -> None:
    for _ in range(4):
        await client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "WrongPass123"},
        )
    success = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": ADMIN_PASSWORD},
    )
    assert success.status_code == 200

    # 成功后计数清零，仍可继续尝试而不会立即 429。
    again = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "WrongPass123"},
    )
    assert again.status_code == 401


async def test_login_validation_error_uses_error_envelope(client) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"username": "admin"}
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    fields = {item["field"] for item in error["details"]["fields"]}
    assert "password" in fields
    assert response.headers["X-Request-Id"] == error["request_id"]


async def test_me_requires_bearer_token(client) -> None:
    response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_TOKEN_INVALID"


async def test_me_rejects_garbage_token(client) -> None:
    response = await client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_TOKEN_INVALID"


async def test_me_returns_principal(client, admin, auth_header) -> None:
    response = await client.get(
        "/api/v1/auth/me", headers=auth_header(admin)
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["id"] == str(admin.id)
    assert data["username"] == "admin"
    assert data["role"] == "admin"
    assert data["status"] == "active"


async def test_me_keeps_working_for_disabled_user(
    client, disabled_user, auth_header
) -> None:
    """D1/ADR-10：停用不回收已签发的 access token。"""

    response = await client.get(
        "/api/v1/auth/me", headers=auth_header(disabled_user)
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "disabled"


async def test_me_rejects_token_of_soft_deleted_user(
    client, participant, auth_header
) -> None:
    headers = auth_header(participant)
    participant.deleted_at = datetime.now(UTC)

    response = await client.get("/api/v1/auth/me", headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_TOKEN_INVALID"


async def test_me_reports_expired_token(client, admin, settings) -> None:
    token = _expired_access_token(admin, settings.secret_key)

    response = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_TOKEN_EXPIRED"


async def test_refresh_issues_new_access_token(client, admin) -> None:
    login = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": ADMIN_PASSWORD},
    )
    refresh_token = login.json()["data"]["refresh_token"]

    response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["token_type"] == "bearer"
    assert data["expires_in"] == 30 * 60
    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me.status_code == 200


async def test_refresh_rejects_access_token(client, admin) -> None:
    login = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": ADMIN_PASSWORD},
    )
    access_token = login.json()["data"]["access_token"]

    response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": access_token}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_TOKEN_INVALID"


async def test_refresh_disabled_user_returns_403(
    client, disabled_user, settings
) -> None:
    token = create_refresh_token(disabled_user.id, settings)

    response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": token}
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "AUTH_ACCOUNT_DISABLED"


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"password": "ValidPass123"}, "username"),
        ({"username": "admin"}, "password"),
        ({"username": "admin", "password": ""}, "password"),
    ],
)
async def test_login_request_validation(client, payload, field) -> None:
    response = await client.post("/api/v1/auth/login", json=payload)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert field in {item["field"] for item in error["details"]["fields"]}


async def test_login_ignores_unknown_fields(client) -> None:
    # 默认 Pydantic 模型忽略多余字段；凭据错误仍按 401 处理。
    response = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "ValidPass123", "extra": 1},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"


async def test_role_change_takes_effect_after_new_token_only(
    client, participant, store, auth_header
) -> None:
    """00 §3.2 / 02 §5.1：角色变更在下次登录或刷新后生效，旧 token 仍按原角色判断。"""
    old_headers = auth_header(participant)
    participant.role = UserRole.ADMIN

    still_participant = await client.get("/api/v1/users", headers=old_headers)
    assert still_participant.status_code == 403
    assert still_participant.json()["error"]["code"] == "FORBIDDEN"

    refreshed = await client.get("/api/v1/users", headers=auth_header(participant))
    assert refreshed.status_code == 200
