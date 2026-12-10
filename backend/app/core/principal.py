"""请求主体：认证依赖解析后的当前用户快照。"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.core.enums import UserRole, UserStatus


@dataclass(frozen=True)
class Principal:
    id: UUID
    username: str
    display_name: str
    role: UserRole
    status: UserStatus

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.ADMIN
