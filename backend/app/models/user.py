"""users 表（02 §5.1）。"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum, Index, String, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import UserRole, UserStatus
from app.db.base import Base, enum_values

if TYPE_CHECKING:
    from app.models.event import Event
    from app.models.registration import Registration


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    display_name: Mapped[str] = mapped_column(String(50), nullable=False)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", values_callable=enum_values, validate_strings=True),
        nullable=False,
        default=UserRole.PARTICIPANT,
        server_default=text("'participant'"),
    )
    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus, name="user_status", values_callable=enum_values, validate_strings=True),
        nullable=False,
        default=UserStatus.ACTIVE,
        server_default=text("'active'"),
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # 反向集合默认不做隐式加载：历史上 `lazy="selectin"` 会让任意一次
    # user 查询级联加载其全部活动与报名（以及这些行上的关系），在名单/鉴权
    # 等读路径上造成数十倍放大。业务代码从不读取这两个集合，需要时请显式
    # 使用 loader option。`lazy="raise"` 可让误用立即暴露，而不是悄悄慢查询。
    events: Mapped[list[Event]] = relationship(
        back_populates="organizer",
        foreign_keys="Event.organizer_id",
        lazy="raise",
    )
    registrations: Mapped[list[Registration]] = relationship(
        back_populates="user",
        foreign_keys="Registration.user_id",
        lazy="raise",
    )

    __table_args__ = (
        Index("uq_users_username", "username", unique=True),
        Index(
            "uq_users_email_active",
            "email",
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND email IS NOT NULL"),
        ),
        Index("idx_users_role", "role", postgresql_where=text("deleted_at IS NULL")),
        Index("idx_users_status", "status", postgresql_where=text("deleted_at IS NULL")),
    )
