"""用户服务：CRUD 规则、最后管理员保护、软删除校验与审计（03 #4–#8）。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.core import audit, security
from app.core.enums import AuditAction, ResourceType, UserRole, UserStatus
from app.core.errors import ApiError, ErrorCode
from app.core.principal import Principal
from app.db.repositories.protocols import UnitOfWork
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


class UserService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def list_users(
        self,
        *,
        role: UserRole | None,
        status: UserStatus | None,
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[User], int]:
        return await self._uow.users.list(
            role=role,
            status=status,
            q=q,
            page=page,
            page_size=page_size,
            sort=sort,
        )

    async def get_user(self, user_id: UUID) -> User:
        user = await self._uow.users.get(user_id)
        if user is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "用户不存在")
        return user

    async def create_user(self, payload: UserCreate, actor: Principal) -> User:
        if await self._uow.users.username_taken(payload.username):
            raise ApiError(409, ErrorCode.USERNAME_TAKEN)

        email = str(payload.email) if payload.email is not None else None
        if email is not None and await self._uow.users.email_taken(email):
            raise ApiError(
                409, ErrorCode.EMAIL_TAKEN, details={"field": "email"}
            )

        security.validate_password_strength(payload.password)
        now = datetime.now(UTC)
        user = User(
            id=uuid4(),
            username=payload.username,
            display_name=payload.display_name,
            email=email,
            password_hash=security.hash_password(payload.password),
            role=payload.role,
            status=UserStatus.ACTIVE,
            last_login_at=None,
            created_at=now,
            updated_at=now,
            deleted_at=None,
        )
        await self._uow.users.add(user)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.USER_CREATE,
            resource_type=ResourceType.USER,
            resource_id=user.id,
            summary=f"创建用户 {user.username}",
            detail={
                "username": user.username,
                "display_name": user.display_name,
                "role": user.role.value,
                "status": user.status.value,
                "email": user.email,
            },
        )
        await self._uow.commit()
        return user

    async def update_user(
        self, user_id: UUID, payload: UserUpdate, actor: Principal
    ) -> User:
        user = await self.get_user(user_id)
        provided = payload.model_fields_set
        changed: dict[str, Any] = {}

        if (
            user.id == actor.id
            and "status" in provided
            and payload.status == UserStatus.DISABLED
        ):
            raise ApiError(409, ErrorCode.USER_SELF_OPERATION)

        loses_active_admin = user.role == UserRole.ADMIN and user.status == UserStatus.ACTIVE and (
            ("role" in provided and payload.role != UserRole.ADMIN)
            or ("status" in provided and payload.status != UserStatus.ACTIVE)
        )
        if loses_active_admin:
            admins = await self._uow.users.lock_active_admins()
            if len(admins) <= 1:
                raise ApiError(409, ErrorCode.USER_LAST_ADMIN)

        if "email" in provided:
            email = str(payload.email) if payload.email is not None else None
            if email is not None and await self._uow.users.email_taken(
                email, exclude_id=user.id
            ):
                raise ApiError(
                    409, ErrorCode.EMAIL_TAKEN, details={"field": "email"}
                )
            if user.email != email:
                user.email = email
                changed["email"] = email

        if "display_name" in provided and payload.display_name is not None:
            if user.display_name != payload.display_name:
                user.display_name = payload.display_name
                changed["display_name"] = payload.display_name

        if "role" in provided and payload.role is not None:
            if user.role != payload.role:
                user.role = payload.role
                changed["role"] = payload.role.value

        if "status" in provided and payload.status is not None:
            if user.status != payload.status:
                user.status = payload.status
                changed["status"] = payload.status.value

        if "password" in provided and payload.password is not None:
            security.validate_password_strength(payload.password)
            user.password_hash = security.hash_password(payload.password)
            # 审计只记录「已变更」，绝不写入密码或哈希。
            changed["password"] = "changed"

        now = datetime.now(UTC)
        user.updated_at = now
        await self._uow.users.save(user)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.USER_UPDATE,
            resource_type=ResourceType.USER,
            resource_id=user.id,
            summary=f"更新用户 {user.username}",
            detail=changed,
        )
        await self._uow.commit()
        return user

    async def delete_user(self, user_id: UUID, actor: Principal) -> None:
        user = await self.get_user(user_id)

        if user.id == actor.id:
            raise ApiError(409, ErrorCode.USER_SELF_OPERATION)

        if user.role == UserRole.ADMIN and user.status == UserStatus.ACTIVE:
            admins = await self._uow.users.lock_active_admins()
            if len(admins) <= 1:
                raise ApiError(409, ErrorCode.USER_LAST_ADMIN)

        events = await self._uow.users.event_count(user.id)
        registrations = await self._uow.users.active_registration_count(user.id)
        if events > 0 or registrations > 0:
            raise ApiError(
                409,
                ErrorCode.USER_IN_USE,
                details={"events": events, "registrations": registrations},
            )

        now = datetime.now(UTC)
        user.deleted_at = now
        user.updated_at = now
        await self._uow.users.save(user)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.USER_DELETE,
            resource_type=ResourceType.USER,
            resource_id=user.id,
            summary=f"删除用户 {user.username}",
            detail={"username": user.username},
        )
        await self._uow.commit()
