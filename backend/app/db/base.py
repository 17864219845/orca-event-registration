"""SQLAlchemy 声明基类与枚举辅助。"""

from __future__ import annotations

from enum import Enum as PyEnum

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def enum_values[E: PyEnum](enum_cls: type[E]) -> list[str]:
    """让数据库枚举存储成员值（admin/organizer/...）而不是成员名。"""
    return [member.value for member in enum_cls]
