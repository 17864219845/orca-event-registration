"""审计同事务语义（ADR-09）与导出用的独立事务例外。"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.core import audit
from app.core.enums import AuditAction, ResourceType, UserRole
from app.core.logging import client_ip_ctx, request_id_ctx
from app.models.audit_log import AuditLog
from app.schemas.user import UserCreate
from app.services.user_service import UserService
from tests.fakes import FakeStore, FakeUnitOfWork


async def test_record_only_stages_until_commit(
    uow: FakeUnitOfWork, store: FakeStore
) -> None:
    log = await audit.record(
        uow.audits,
        actor_id=None,
        actor_role=UserRole.ADMIN,
        action=AuditAction.USER_UPDATE,
        resource_type=ResourceType.USER,
        summary="staged",
    )

    assert uow.pending_audits == [log]
    assert store.audit_logs == []
    assert uow.commit_calls == 0

    await uow.commit()
    assert store.audit_logs == [log]


async def test_record_rollback_discards_pending_audit(
    uow: FakeUnitOfWork, store: FakeStore
) -> None:
    await audit.record(
        uow.audits,
        actor_id=None,
        actor_role=UserRole.ADMIN,
        action=AuditAction.USER_UPDATE,
        resource_type=ResourceType.USER,
    )

    await uow.rollback()

    assert uow.pending_audits == []
    assert store.audit_logs == []


async def test_business_failure_does_not_persist_audit(
    uow: FakeUnitOfWork, store: FakeStore, admin
) -> None:
    """commit 失败时业务与审计一起不落库，证明审计没有独立提交。"""

    async def failing_commit() -> None:
        raise RuntimeError("commit failed")

    uow.commit = failing_commit  # type: ignore[method-assign]
    service = UserService(uow)
    actor = admin  # ORM User 具备 id/role，与 Principal 字段同构
    payload = UserCreate(
        username="txuser",
        display_name="事务用户",
        password="TxUserPass123",
    )

    with pytest.raises(RuntimeError, match="commit failed"):
        await service.create_user(payload, actor)  # type: ignore[arg-type]

    assert len(uow.pending_audits) == 1
    assert uow.pending_audits[0].action == "user.create"
    assert store.audit_logs == []

    await uow.rollback()
    assert uow.pending_audits == []


class _FakeAsyncSession:
    def __init__(self, sink: list[AuditLog]) -> None:
        self._sink = sink
        self.added: list[AuditLog] = []
        self.committed = False
        self.rolled_back = False

    def add(self, log: AuditLog) -> None:
        self.added.append(log)

    async def commit(self) -> None:
        self.committed = True
        self._sink.extend(self.added)

    async def rollback(self) -> None:
        self.rolled_back = True

    async def __aenter__(self) -> _FakeAsyncSession:
        return self

    async def __aexit__(self, *exc_info: Any) -> bool:
        return False


class _FakeSessionFactory:
    def __init__(self, sink: list[AuditLog]) -> None:
        self._sink = sink
        self.sessions: list[_FakeAsyncSession] = []

    def __call__(self) -> _FakeAsyncSession:
        session = _FakeAsyncSession(self._sink)
        self.sessions.append(session)
        return session


async def test_record_independent_commits_in_own_session() -> None:
    sink: list[AuditLog] = []
    factory = _FakeSessionFactory(sink)

    log = await audit.record_independent(
        factory,  # type: ignore[arg-type]
        actor_id=None,
        actor_role=UserRole.ADMIN,
        action=AuditAction.REGISTRATION_EXPORT,
        resource_type=ResourceType.REGISTRATION,
        resource_id=None,
        summary="导出",
        request_id="export-req-1",
        ip="10.0.0.9",
    )

    assert len(factory.sessions) == 1
    session = factory.sessions[0]
    assert session.committed is True
    assert session.rolled_back is False
    assert sink == [log]
    assert log.request_id == "export-req-1"
    assert log.ip == "10.0.0.9"


def test_build_log_pulls_request_context() -> None:
    request_token = request_id_ctx.set("ctx-request-01")
    client_token = client_ip_ctx.set("192.168.1.10")
    try:
        log = audit.build_log(
            actor_id=None,
            actor_role=UserRole.ORGANIZER,
            action=AuditAction.EVENT_CREATE,
            resource_type=ResourceType.EVENT,
        )
    finally:
        request_id_ctx.reset(request_token)
        client_ip_ctx.reset(client_token)

    assert log.request_id == "ctx-request-01"
    assert log.ip == "192.168.1.10"
    assert log.actor_role == "organizer"
    assert log.action == "event.create"
    assert log.resource_type == "event"


def test_build_log_sanitizes_detail_for_jsonb() -> None:
    organizer_id = uuid4()
    occurred_at = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

    log = audit.build_log(
        actor_id=None,
        actor_role=UserRole.ADMIN,
        action=AuditAction.EVENT_TRANSFER,
        resource_type=ResourceType.EVENT,
        detail={
            "organizer_id": organizer_id,
            "at": occurred_at,
            "role": UserRole.ORGANIZER,
            "nested": [organizer_id, {"at": occurred_at}],
            "count": 1,
            "flag": True,
            "none": None,
        },
    )

    # 断言 JSON 可序列化（JSONB 写入）且值已转换。
    json.dumps(log.detail)
    assert log.detail["organizer_id"] == str(organizer_id)
    assert log.detail["at"] == occurred_at.isoformat()
    assert log.detail["role"] == "organizer"
    assert log.detail["nested"] == [str(organizer_id), {"at": occurred_at.isoformat()}]
    assert log.detail["count"] == 1
    assert log.detail["flag"] is True
    assert log.detail["none"] is None


def test_build_log_requires_actor_role() -> None:
    with pytest.raises(ValueError, match="actor_role"):
        audit.build_log(
            actor_id=None,
            actor_role=None,
            action=AuditAction.AUTH_LOGIN,
            resource_type=ResourceType.AUTH,
        )


async def test_audit_writer_protocol_accepts_sequence_like_fakes() -> None:
    class Writer:
        def __init__(self) -> None:
            self.logs: Sequence[AuditLog] = []

        async def add(self, log: AuditLog) -> None:
            self.logs = [*self.logs, log]

    writer = Writer()
    await audit.record(
        writer,
        actor_id=None,
        actor_role=UserRole.ADMIN,
        action=AuditAction.CATEGORY_DELETE,
        resource_type=ResourceType.CATEGORY,
    )
    assert len(writer.logs) == 1
