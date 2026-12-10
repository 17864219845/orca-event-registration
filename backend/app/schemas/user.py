"""用户请求/响应模型（依据 03 #4–#8、§6.12）。"""

from __future__ import annotations

from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.core.enums import UserRole, UserStatus
from app.schemas.common import ShanghaiDateTime

USERNAME_PATTERN = r"^[a-zA-Z0-9._-]{3,50}$"


class UserDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    display_name: str
    email: str | None
    role: UserRole
    status: UserStatus
    last_login_at: ShanghaiDateTime | None
    created_at: ShanghaiDateTime
    updated_at: ShanghaiDateTime


class UserCreate(BaseModel):
    username: str = Field(pattern=USERNAME_PATTERN)
    display_name: str = Field(min_length=1, max_length=50)
    role: UserRole = UserRole.PARTICIPANT
    password: str = Field(min_length=8, max_length=128)
    email: EmailStr | None = None

    @field_validator("display_name")
    @classmethod
    def _strip_display_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("显示名不能为空")
        return stripped


class UserUpdate(BaseModel):
    """PATCH 部分更新；``username`` 不可提交（03 #7）。"""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=50)
    email: EmailStr | None = None
    role: UserRole | None = None
    status: UserStatus | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("display_name")
    @classmethod
    def _strip_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("显示名不能为空")
        return stripped

    @model_validator(mode="after")
    def _reject_explicit_null(self) -> UserUpdate:
        # email 允许显式 null（清空），其余字段显式 null 视为非法输入。
        for field_name in ("display_name", "role", "status", "password"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self
