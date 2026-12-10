"""v1 路由聚合器：后续 worker 只填充各模块，不修改本文件。"""

from fastapi import APIRouter

from app.api.v1 import audit_logs, auth, categories, events, registrations, users

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(categories.router)
api_router.include_router(events.router)
api_router.include_router(registrations.router)
api_router.include_router(audit_logs.router)

__all__ = ["api_router"]
