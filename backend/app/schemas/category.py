"""分类请求/响应模型（依据 03 #9–#12、§6.12）。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import ShanghaiDateTime


def _strip_name(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("分类名不能为空")
    return stripped


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    sort_order: int
    is_active: bool
    created_at: ShanghaiDateTime
    updated_at: ShanghaiDateTime


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=200)
    sort_order: int = 0
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _strip_name(value)


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=200)
    sort_order: int | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        return None if value is None else _strip_name(value)

    @model_validator(mode="after")
    def _reject_explicit_null(self) -> CategoryUpdate:
        for field_name in ("name", "sort_order", "is_active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为 null")
        return self
