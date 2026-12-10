"""SQLAlchemy 模型（依据 02 §5）。导入本模块即注册全部表到 ``Base.metadata``。"""

from app.models.audit_log import AuditLog
from app.models.category import Category
from app.models.event import Event
from app.models.registration import Registration
from app.models.user import User

__all__ = ["AuditLog", "Category", "Event", "Registration", "User"]
