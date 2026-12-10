"""健康检查、请求 ID、统一错误包、安全与配置的核心行为。"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.api.v1.router import api_router
from app.core.config import Settings
from app.core.enums import UserRole
from app.core.errors import ApiError, ErrorCode, build_error_body
from app.core.logging import resolve_request_id
from app.core.query import pagination_bounds, parse_sort
from app.core.rate_limit import FixedWindowRateLimiter
from app.core.security import (
    TOKEN_TYPE_ACCESS,
    TOKEN_TYPE_REFRESH,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.main import create_app
from app.schemas.common import build_meta, serialize_datetime


async def test_healthz_returns_ok_with_request_id(client) -> None:
    response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-Id"]


async def test_readyz_returns_ok(client) -> None:
    response = await client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"db": "ok"}}


async def test_readyz_returns_503_when_database_unavailable(
    client, fake_session
) -> None:
    fake_session.fail = True

    response = await client.get("/readyz")

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "SERVICE_UNAVAILABLE"
    assert error["request_id"] == response.headers["X-Request-Id"]
    assert response.headers["Retry-After"] == "5"


async def test_valid_client_request_id_is_echoed(client) -> None:
    response = await client.get("/healthz", headers={"X-Request-Id": "client-req-01"})

    assert response.status_code == 200
    assert response.headers["X-Request-Id"] == "client-req-01"


async def test_invalid_client_request_id_is_replaced(client) -> None:
    for invalid in ("short", "has space", "bad*chars!!"):
        response = await client.get("/healthz", headers={"X-Request-Id": invalid})
        assert response.status_code == 200
        generated = response.headers["X-Request-Id"]
        assert generated != invalid
        assert len(generated) == 36  # UUID


async def test_error_envelope_contains_request_id(client) -> None:
    response = await client.get("/api/v1/users")

    assert response.status_code == 401
    error = response.json()["error"]
    assert set(error) == {"code", "message", "request_id"}
    assert error["code"] == "AUTH_TOKEN_INVALID"
    assert error["request_id"] == response.headers["X-Request-Id"]


async def test_unknown_route_returns_not_found(client) -> None:
    response = await client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_method_not_allowed_uses_error_envelope(client) -> None:
    response = await client.put("/healthz")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


async def test_openapi_contains_m0_m1_endpoints(application) -> None:
    schema = application.openapi()
    paths = schema["paths"]

    for path in (
        "/healthz",
        "/readyz",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/me",
        "/api/v1/users",
        "/api/v1/users/{user_id}",
        "/api/v1/categories",
        "/api/v1/categories/{category_id}",
    ):
        assert path in paths, path


async def test_request_log_includes_authenticated_user_id(
    client, admin, auth_header, caplog
) -> None:
    """01 §8：每条请求日志都带 user_id。"""
    caplog.set_level(logging.INFO, logger="app.request")

    response = await client.get("/api/v1/auth/me", headers=auth_header(admin))

    assert response.status_code == 200
    records = [
        record
        for record in caplog.records
        if record.name == "app.request" and record.getMessage() == "http_request"
    ]
    assert records
    assert getattr(records[-1], "user_id", None) == str(admin.id)


def test_router_aggregator_includes_implemented_modules() -> None:
    from app.api.v1 import audit_logs, events, registrations

    included = [
        route.include_context.included_router for route in api_router.routes
    ]
    assert len(included) == 6  # auth/users/categories + events + registrations + audit
    # events/registrations/audit_logs 均已实现，需由聚合器挂载且路由非空。
    for module in (events, registrations, audit_logs):
        assert hasattr(module, "router")
        assert module.router.routes
        assert module.router in included


def test_parse_sort_accepts_whitelist_and_rejects_unknown() -> None:
    assert parse_sort("username,-created_at", {"username", "created_at"}, []) == [
        ("username", False),
        ("created_at", True),
    ]
    assert parse_sort(None, {"username"}, ["username"]) == [("username", False)]

    with pytest.raises(ApiError) as raised:
        parse_sort("password_hash", {"username"}, ["username"])
    assert raised.value.status_code == 422
    assert raised.value.code == ErrorCode.VALIDATION_ERROR


def test_pagination_and_meta() -> None:
    assert pagination_bounds(1, 20) == (20, 0)
    assert pagination_bounds(3, 10) == (10, 20)
    assert build_meta(1, 20, 0).total_pages == 0
    assert build_meta(2, 20, 41).total_pages == 3


def test_rate_limiter_fixed_window_and_reset() -> None:
    limiter = FixedWindowRateLimiter(limit=2, window_seconds=60)
    assert limiter.hit("k") == (True, 0)
    assert limiter.hit("k") == (True, 0)
    allowed, retry_after = limiter.hit("k")
    assert allowed is False
    assert 1 <= retry_after <= 60

    assert limiter.hit("other") == (True, 0)
    limiter.reset("k")
    assert limiter.hit("k") == (True, 0)
    limiter.clear()
    assert limiter.hit("k") == (True, 0)


def test_password_hashing_uses_argon2id() -> None:
    hashed = hash_password("SecretPass123")

    assert hashed.startswith("$argon2id$")
    assert hashed != "SecretPass123"
    assert verify_password("SecretPass123", hashed)
    assert not verify_password("WrongPass123", hashed)
    assert not verify_password("SecretPass123", "not-a-hash")


def test_password_strength_rules() -> None:
    validate_password_strength("LongEnough123")

    with pytest.raises(ApiError) as short:
        validate_password_strength("short")
    assert short.value.status_code == 422

    with pytest.raises(ApiError) as weak:
        validate_password_strength("password")
    assert weak.value.details == {
        "fields": [{"field": "password", "message": "密码过于简单"}]
    }


def test_access_and_refresh_token_semantics(settings) -> None:
    from uuid import uuid4

    user_id = uuid4()
    access, expires_in = create_access_token(user_id, UserRole.ADMIN, settings)
    refresh = create_refresh_token(user_id, settings)

    assert expires_in == settings.access_token_expire_minutes * 60
    claims = decode_token(access, TOKEN_TYPE_ACCESS, settings)
    assert claims.sub == user_id
    assert claims.role == UserRole.ADMIN
    assert decode_token(refresh, TOKEN_TYPE_REFRESH, settings).sub == user_id

    with pytest.raises(ApiError) as wrong_type:
        decode_token(access, TOKEN_TYPE_REFRESH, settings)
    assert wrong_type.value.code == ErrorCode.AUTH_TOKEN_INVALID

    with pytest.raises(ApiError) as tampered:
        decode_token(access + "x", TOKEN_TYPE_ACCESS, settings)
    assert tampered.value.code == ErrorCode.AUTH_TOKEN_INVALID


def test_access_token_expiry_is_capped_at_30_minutes() -> None:
    settings = Settings(access_token_expire_minutes=30)
    assert settings.access_token_expire_minutes == 30

    with pytest.raises(ValidationError):
        Settings(access_token_expire_minutes=31)


def test_create_app_validates_secret_key() -> None:
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(
            Settings(
                secret_key="too-short",
                database_url="postgresql+asyncpg://u:p@localhost/db",
            )
        )


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        create_app(
            Settings(
                app_env="production",
                secret_key="x" * 32,
                database_url="postgresql+asyncpg://u:p@localhost/db",
                cors_origins="*",
            )
        )


def test_serialize_datetime_to_shanghai_offset() -> None:
    value = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

    assert serialize_datetime(value) == "2026-01-01T08:00:00+08:00"


def test_resolve_request_id_validation() -> None:
    assert resolve_request_id("abcde-123") == "abcde-123"
    assert resolve_request_id("bad value!") != "bad value!"
    assert resolve_request_id(None) != ""


def test_build_error_body_shape() -> None:
    body = build_error_body(
        ErrorCode.NOT_FOUND, "资源不存在", {"id": "x"}, request_id="rid-000001"
    )

    assert body == {
        "error": {
            "code": "NOT_FOUND",
            "message": "资源不存在",
            "details": {"id": "x"},
            "request_id": "rid-000001",
        }
    }
