"""分类服务：CRUD、名称唯一、引用检查与审计（03 #9–#12）。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.core import audit
from app.core.enums import AuditAction, ResourceType
from app.core.errors import ApiError, ErrorCode
from app.core.principal import Principal
from app.db.repositories.protocols import UnitOfWork
from app.models.category import Category
from app.schemas.category import CategoryCreate, CategoryUpdate


class CategoryService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def list_categories(
        self,
        actor: Principal,
        *,
        include_inactive: bool,
        q: str | None,
        page: int,
        page_size: int,
        sort: str | None,
    ) -> tuple[Sequence[Category], int]:
        # include_inactive 仅对 admin 生效；其他角色始终只看到启用分类。
        effective_include_inactive = bool(include_inactive and actor.is_admin)
        return await self._uow.categories.list(
            include_inactive=effective_include_inactive,
            q=q,
            page=page,
            page_size=page_size,
            sort=sort,
        )

    async def create_category(
        self, payload: CategoryCreate, actor: Principal
    ) -> Category:
        if await self._uow.categories.name_taken(payload.name):
            raise ApiError(
                409, ErrorCode.CATEGORY_NAME_TAKEN, details={"field": "name"}
            )
        now = datetime.now(UTC)
        category = Category(
            id=uuid4(),
            name=payload.name,
            description=payload.description,
            sort_order=payload.sort_order,
            is_active=payload.is_active,
            created_at=now,
            updated_at=now,
            deleted_at=None,
        )
        await self._uow.categories.add(category)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.CATEGORY_CREATE,
            resource_type=ResourceType.CATEGORY,
            resource_id=category.id,
            summary=f"创建分类 {category.name}",
            detail={
                "name": category.name,
                "description": category.description,
                "sort_order": category.sort_order,
                "is_active": category.is_active,
            },
        )
        await self._uow.commit()
        return category

    async def update_category(
        self, category_id: UUID, payload: CategoryUpdate, actor: Principal
    ) -> Category:
        category = await self._get_category(category_id)
        provided = payload.model_fields_set
        changed: dict[str, Any] = {}

        if "name" in provided and payload.name is not None:
            if payload.name != category.name:
                if await self._uow.categories.name_taken(
                    payload.name, exclude_id=category.id
                ):
                    raise ApiError(
                        409,
                        ErrorCode.CATEGORY_NAME_TAKEN,
                        details={"field": "name"},
                    )
                category.name = payload.name
                changed["name"] = payload.name

        if "description" in provided and category.description != payload.description:
            category.description = payload.description
            changed["description"] = payload.description

        if "sort_order" in provided and payload.sort_order is not None:
            if category.sort_order != payload.sort_order:
                category.sort_order = payload.sort_order
                changed["sort_order"] = payload.sort_order

        if "is_active" in provided and payload.is_active is not None:
            if category.is_active != payload.is_active:
                category.is_active = payload.is_active
                changed["is_active"] = payload.is_active

        category.updated_at = datetime.now(UTC)
        await self._uow.categories.save(category)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.CATEGORY_UPDATE,
            resource_type=ResourceType.CATEGORY,
            resource_id=category.id,
            summary=f"更新分类 {category.name}",
            detail=changed,
        )
        await self._uow.commit()
        return category

    async def delete_category(self, category_id: UUID, actor: Principal) -> None:
        category = await self._uow.categories.lock(category_id)
        if category is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "分类不存在")

        references = await self._uow.categories.event_reference_count(category.id)
        if references > 0:
            raise ApiError(
                409,
                ErrorCode.CATEGORY_IN_USE,
                details={"events": references},
            )

        now = datetime.now(UTC)
        category.deleted_at = now
        category.updated_at = now
        await self._uow.categories.save(category)
        await audit.record(
            self._uow.audits,
            actor_id=actor.id,
            actor_role=actor.role,
            action=AuditAction.CATEGORY_DELETE,
            resource_type=ResourceType.CATEGORY,
            resource_id=category.id,
            summary=f"删除分类 {category.name}",
            detail={"name": category.name},
        )
        await self._uow.commit()

    async def _get_category(self, category_id: UUID) -> Category:
        category = await self._uow.categories.get(category_id)
        if category is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "分类不存在")
        return category
