"""events 表（02 §5.3）。"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import EventStatus
from app.db.base import Base, enum_values

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.registration import Registration
    from app.models.user import User


class Event(Base):
    __tablename__ = "events"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    organizer_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[EventStatus] = mapped_column(
        Enum(
            EventStatus, name="event_status", values_callable=enum_values, validate_strings=True
        ),
        nullable=False,
        default=EventStatus.DRAFT,
        server_default=text("'draft'"),
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location: Mapped[str] = mapped_column(String(300), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    registration_deadline: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    category: Mapped[Category] = relationship(lazy="selectin")
    organizer: Mapped[User] = relationship(
        back_populates="events", foreign_keys=[organizer_id], lazy="selectin"
    )
    # 名单页每次只取 50 行；这里隐式 selectin 整个活动报名集合会加载 500 行
    # 再级联它们的 user/event，读路径成本被放大数十倍。业务代码从不读取该
    # 集合，需要时显式 loader option；`lazy="raise"` 让误用立即报错。
    registrations: Mapped[list[Registration]] = relationship(
        back_populates="event", lazy="raise", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_events_capacity"),
        CheckConstraint("end_at > start_at", name="ck_events_time_order"),
        CheckConstraint("registration_deadline <= start_at", name="ck_events_deadline"),
        CheckConstraint(
            "status <> 'cancelled' OR cancel_reason IS NOT NULL",
            name="ck_events_cancel_reason",
        ),
        Index(
            "idx_events_status_start",
            "status",
            "start_at",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_events_category_start",
            "category_id",
            "start_at",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_events_organizer_status",
            "organizer_id",
            "status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_events_deadline",
            "registration_deadline",
            postgresql_where=text("status = 'published'"),
        ),
    )
