"""健康检查：根路径 /healthz、/readyz（03 #29–#30）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ErrorCode, build_error_body
from app.core.logging import get_logger
from app.db.session import get_session
from app.schemas.common import HealthResponse, ReadyResponse

logger = get_logger(__name__)

router = APIRouter(tags=["健康检查"])


@router.get("/healthz", response_model=HealthResponse, summary="存活检查")
async def healthz() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/readyz",
    response_model=ReadyResponse,
    summary="依赖就绪检查",
    responses={503: {"description": "数据库不可用"}},
)
async def readyz(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ReadyResponse | JSONResponse:
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - 任何数据库故障都视为未就绪
        logger.warning("readyz_db_check_failed", exc_info=exc)
        return JSONResponse(
            status_code=503,
            content=build_error_body(
                ErrorCode.SERVICE_UNAVAILABLE,
                "数据库不可用",
            ),
            headers={"Retry-After": "5"},
        )
    return ReadyResponse(status="ok", checks={"db": "ok"})
