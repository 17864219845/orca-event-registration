"""审计钩子骨架（依据 02 §5.5、03 §9.3、01 ADR-09）。

``record`` 只负责组装 ``audit_logs`` 记录并交给业务事务内的 writer，
不自行提交；由 service 层与业务写操作一起 commit，业务回滚则日志不落。
导出等流式读操作使用 :func:`record_independent`，在开始流式响应前用独立
事务写入（03 §9.3 的例外）。
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.enums import AuditAction, ResourceType, UserRole
from app.core.logging import client_ip_ctx, request_id_ctx
from app.models.audit_log import AuditLog


class AuditWriter(Protocol):
    """业务事务内的审计写入端（SQL 仓储 / 测试替身）。"""

    async def add(self, log: AuditLog) -> None: ...


@dataclass(frozen=True)
class AuditActor:
    id: UUID | None
    role: UserRole | str


def _enum_value(value: Any) -> str:
    return str(getattr(value, "value", value))


def _json_safe(value: Any) -> Any:
    """把 detail 递归转换为 JSONB 可序列化的原始类型。

    审计 detail 可能包含 UUID（如 organizer_id）、枚举或时间；JSONB 使用
    ``json.dumps``，直接存这些对象会报错，因此在写入前统一转换。
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return _json_safe(value.value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_json_safe(item) for item in value]
    return str(value)


def build_log(
    *,
    actor_id: UUID | None,
    actor_role: UserRole | str | None,
    action: AuditAction | str,
    resource_type: ResourceType | str,
    resource_id: UUID | None = None,
    summary: str | None = None,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
    request_id: str | None = None,
) -> AuditLog:
    """组装审计实体；不写库、不提交。"""
    if actor_role is None:
        raise ValueError("audit_logs.actor_role 不可为空")
    return AuditLog(
        actor_id=actor_id,
        actor_role=_enum_value(actor_role),
        action=_enum_value(action),
        resource_type=_enum_value(resource_type),
        resource_id=resource_id,
        summary=summary,
        detail=_json_safe(detail) if detail is not None else None,
        ip=ip if ip is not None else client_ip_ctx.get(),
        request_id=request_id if request_id is not None else request_id_ctx.get(),
    )


async def record(
    writer: AuditWriter,
    *,
    actor_id: UUID | None,
    actor_role: UserRole | str | None,
    action: AuditAction | str,
    resource_type: ResourceType | str,
    resource_id: UUID | None = None,
    summary: str | None = None,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
    request_id: str | None = None,
) -> AuditLog:
    """与业务写操作同事务写入一条审计记录。"""
    log = build_log(
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        summary=summary,
        detail=detail,
        ip=ip,
        request_id=request_id,
    )
    await writer.add(log)
    return log


@asynccontextmanager
async def _session_scope(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def record_independent(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    actor_id: UUID | None,
    actor_role: UserRole | str | None,
    action: AuditAction | str,
    resource_type: ResourceType | str,
    resource_id: UUID | None = None,
    summary: str | None = None,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
    request_id: str | None = None,
) -> AuditLog:
    """独立事务写审计（导出前置审计例外）；提交后返回。"""
    log = build_log(
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        summary=summary,
        detail=detail,
        ip=ip,
        request_id=request_id,
    )
    async with _session_scope(session_factory) as session:
        session.add(log)
        await session.commit()
    return log
