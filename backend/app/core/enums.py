"""枚举单一来源（依据 02 §3）。数据库枚举类型名与取值必须与这里完全一致。"""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "admin"
    ORGANIZER = "organizer"
    PARTICIPANT = "participant"


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class EventStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    CANCELLED = "cancelled"
    FINISHED = "finished"


class RegistrationStatus(StrEnum):
    REGISTERED = "registered"
    CHECKED_IN = "checked_in"
    CANCELLED = "cancelled"


class RegistrationStatusAlias(StrEnum):
    """仅用于名单/导出筛选参数，不是数据库枚举值（02 §3.4）。"""

    ACTIVE = "active"
    ALL = "all"
    REGISTERED = "registered"
    CHECKED_IN = "checked_in"
    CANCELLED = "cancelled"


class AuditAction(StrEnum):
    AUTH_LOGIN = "auth.login"
    USER_CREATE = "user.create"
    USER_UPDATE = "user.update"
    USER_DELETE = "user.delete"
    CATEGORY_CREATE = "category.create"
    CATEGORY_UPDATE = "category.update"
    CATEGORY_DELETE = "category.delete"
    EVENT_CREATE = "event.create"
    EVENT_UPDATE = "event.update"
    EVENT_PUBLISH = "event.publish"
    EVENT_CANCEL = "event.cancel"
    EVENT_FINISH = "event.finish"
    EVENT_TRANSFER = "event.transfer"
    EVENT_DELETE = "event.delete"
    REGISTRATION_CREATE = "registration.create"
    REGISTRATION_CANCEL = "registration.cancel"
    REGISTRATION_CHECK_IN = "registration.check_in"
    REGISTRATION_EXPORT = "registration.export"


class ResourceType(StrEnum):
    USER = "user"
    CATEGORY = "category"
    EVENT = "event"
    REGISTRATION = "registration"
    AUTH = "auth"


class RegistrationClosedReason(StrEnum):
    """活动详情派生字段（02 §3.7），非数据库枚举。"""

    NOT_PUBLISHED = "not_published"
    STARTED = "started"
    DEADLINE_PASSED = "deadline_passed"
    FULL = "full"


ACTIVE_REGISTRATION_STATUSES = (RegistrationStatus.REGISTERED, RegistrationStatus.CHECKED_IN)
