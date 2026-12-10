"""种子脚本：初始管理员 + 3 个分类，幂等（依据 02 §8、08 T-05）。

用法::

    uv run python -m app.seed

连接串优先取 ``MIGRATION_DATABASE_URL``（06 §3.1：seed 使用属主账号），
否则取 ``DATABASE_URL``。重复执行不会覆盖已存在记录，也不会重置密码。
"""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings, get_settings
from app.core.enums import UserRole, UserStatus
from app.core.password import hash_password
from app.models.category import Category
from app.models.user import User

SEED_CATEGORIES: tuple[tuple[str, int], ...] = (
    ("培训", 10),
    ("会议", 20),
    ("文体活动", 30),
)


def _database_url(settings: Settings) -> str:
    url = os.environ.get("MIGRATION_DATABASE_URL") or settings.database_url
    if not url:
        raise RuntimeError("必须配置 MIGRATION_DATABASE_URL 或 DATABASE_URL")
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+asyncpg://", 1)
    return url


async def seed(settings: Settings | None = None) -> dict[str, int]:
    """执行幂等种子，返回本次新建数量。"""
    settings = settings or get_settings()
    engine = create_async_engine(_database_url(settings), pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    created = {"users": 0, "categories": 0}

    try:
        async with session_factory() as session:
            admin = (
                await session.execute(
                    select(User).where(User.username == settings.admin_username)
                )
            ).scalar_one_or_none()
            if admin is None:
                initial_password = settings.admin_initial_password or os.environ.get(
                    "ADMIN_INITIAL_PASSWORD"
                )
                if not initial_password:
                    raise RuntimeError(
                        "首次创建管理员必须提供 ADMIN_INITIAL_PASSWORD"
                    )
                if len(initial_password) < 8:
                    raise RuntimeError("ADMIN_INITIAL_PASSWORD 至少 8 位")
                now = datetime.now(UTC)
                session.add(
                    User(
                        username=settings.admin_username,
                        display_name="系统管理员",
                        email=None,
                        password_hash=hash_password(initial_password),
                        role=UserRole.ADMIN,
                        status=UserStatus.ACTIVE,
                        last_login_at=None,
                        created_at=now,
                        updated_at=now,
                        deleted_at=None,
                    )
                )
                created["users"] += 1
            # admin 已存在：跳过，绝不重置密码（02 §8）。

            for name, sort_order in SEED_CATEGORIES:
                existing = (
                    await session.execute(
                        select(Category).where(
                            Category.name == name,
                            Category.deleted_at.is_(None),
                        )
                    )
                ).scalar_one_or_none()
                if existing is not None:
                    continue
                now = datetime.now(UTC)
                session.add(
                    Category(
                        name=name,
                        description=None,
                        sort_order=sort_order,
                        is_active=True,
                        created_at=now,
                        updated_at=now,
                        deleted_at=None,
                    )
                )
                created["categories"] += 1

            await session.commit()
    finally:
        await engine.dispose()

    return created


def main() -> None:
    created = asyncio.run(seed())
    print(
        "seed complete: "
        f"users+{created['users']}, categories+{created['categories']}"
    )


if __name__ == "__main__":
    main()
