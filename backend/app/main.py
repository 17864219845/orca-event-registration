"""FastAPI 应用入口（uvicorn app.main:app）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import RequestContextMiddleware, configure_logging, get_logger
from app.core.rate_limit import FixedWindowRateLimiter
from app.db.session import dispose_engine
from app.health import router as health_router

logger = get_logger(__name__)


def _validate_settings(settings: Settings) -> None:
    if len(settings.secret_key) < 32:
        raise RuntimeError("SECRET_KEY 必须配置且至少 32 位")
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL 必须配置")
    if settings.app_env == "production" and "*" in settings.cors_origin_list:
        raise RuntimeError("生产环境 CORS_ORIGINS 不允许使用 *")


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    _validate_settings(settings)
    configure_logging(settings.log_level)

    docs_kwargs: dict[str, Any] = {
        "docs_url": "/docs" if settings.docs_enabled else None,
        "redoc_url": "/redoc" if settings.docs_enabled else None,
        "openapi_url": "/openapi.json" if settings.docs_enabled else None,
    }
    app = FastAPI(
        title="活动报名系统 API",
        version="0.1.0",
        description="Event registration backend (FastAPI + SQLAlchemy 2 async)",
        lifespan=_lifespan,
        **docs_kwargs,
    )
    app.state.settings = settings
    app.state.login_limiter = FixedWindowRateLimiter(limit=5, window_seconds=60)

    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
            expose_headers=["X-Request-Id", "Content-Disposition", "Retry-After"],
        )
    # 最后添加的中间件最外层，确保错误响应也带 X-Request-Id。
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
