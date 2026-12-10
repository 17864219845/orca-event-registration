"""应用配置：环境变量与默认值（依据 06 §3.1）。"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


class Settings(BaseSettings):
    """06 §3.1 的应用环境变量。

    ``SECRET_KEY`` 与 ``DATABASE_URL`` 在文档中为必填；这里保留空默认值以便
    Alembic/种子等无 API 上下文的命令可以构造配置，真正的必填校验在
    :func:`app.main.create_app` 中执行，保证进程启动时快速失败。
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    secret_key: str = ""
    database_url: str = ""
    migration_database_url: str | None = None

    access_token_expire_minutes: int = Field(default=30, ge=1, le=30)
    refresh_token_expire_days: int = Field(default=7, ge=1)

    log_level: str = "INFO"
    cors_origins: str = ""
    tz: str = "Asia/Shanghai"

    admin_initial_password: str | None = None
    admin_username: str = "admin"

    argon2_time_cost: int = Field(default=3, ge=1, le=10)
    argon2_memory_cost: int = Field(default=65536, ge=8)
    argon2_parallelism: int = Field(default=4, ge=1, le=16)

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        normalized = value.upper()
        if normalized not in VALID_LOG_LEVELS:
            raise ValueError(f"LOG_LEVEL 必须为 {sorted(VALID_LOG_LEVELS)} 之一")
        return normalized

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS_ORIGINS 以逗号分隔；空字符串表示不启用跨域。"""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def docs_enabled(self) -> bool:
        """仅 development 环境开放 /docs（06 §3.1、§9）。"""
        return self.app_env == "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """进程内单例配置。"""
    return Settings()
