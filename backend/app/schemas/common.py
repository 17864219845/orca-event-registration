"""统一响应包、分页与时间序列化（依据 03 §2.1、§6.12）。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, PlainSerializer

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def serialize_datetime(value: datetime) -> str:
    """统一输出 ISO 8601 带 +08:00 偏移（03 §1）。"""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(SHANGHAI_TZ).isoformat(timespec="seconds")


ShanghaiDateTime = Annotated[datetime, PlainSerializer(serialize_datetime, return_type=str)]


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class DataResponse[T](BaseModel):
    data: T


class ListResponse[T](BaseModel):
    data: list[T]
    meta: PageMeta


def build_meta(page: int, page_size: int, total: int) -> PageMeta:
    total_pages = (total + page_size - 1) // page_size if total > 0 else 0
    return PageMeta(page=page, page_size=page_size, total=total, total_pages=total_pages)


class HealthResponse(BaseModel):
    status: str


class ReadyResponse(BaseModel):
    status: str
    checks: dict[str, str]
