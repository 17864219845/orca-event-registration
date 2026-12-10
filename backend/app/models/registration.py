"""registrations 表（02 §5.4）。"""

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
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import RegistrationStatus
from app.db.base import Base, enum_values

if TYPE_CHECKING:
    from app.models.event import Event
    from app.models.user import User


class Registration(Base):
    __tablename__ = "registrations"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[RegistrationStatus] = mapped_column(
        Enum(
            RegistrationStatus,
            name="registration_status",
            values_callable=enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=RegistrationStatus.REGISTERED,
        server_default=text("'registered'"),
    )
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checked_in_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    event: Mapped[Event] = relationship(back_populates="registrations", lazy="selectin")
    user: Mapped[User] = relationship(
        back_populates="registrations", foreign_keys=[user_id], lazy="selectin"
    )
    checked_in_by_user: Mapped[User | None] = relationship(
        foreign_keys=[checked_in_by], lazy="selectin"
    )

    __table_args__ = (
        Index("uq_registrations_event_user", "event_id", "user_id", unique=True),
        Index("idx_registrations_event_status", "event_id", "status", "registered_at"),
        Index("idx_registrations_user", "user_id", text("registered_at DESC")),
        CheckConstraint(
            "status <> 'cancelled' OR cancelled_at IS NOT NULL",
            name="ck_registrations_cancelled_at",
        ),
        CheckConstraint(
            "status <> 'checked_in' OR checked_in_at IS NOT NULL",
            name="ck_registrations_checked_at",
        ),
    )
