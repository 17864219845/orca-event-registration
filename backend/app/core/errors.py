"""统一错误包与异常处理器（依据 03 §2.2、§7）。"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger, request_id_ctx

logger = get_logger(__name__)


class ErrorCode(StrEnum):
    AUTH_INVALID_CREDENTIALS = "AUTH_INVALID_CREDENTIALS"
    AUTH_TOKEN_INVALID = "AUTH_TOKEN_INVALID"
    AUTH_TOKEN_EXPIRED = "AUTH_TOKEN_EXPIRED"
    AUTH_ACCOUNT_DISABLED = "AUTH_ACCOUNT_DISABLED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    EVENT_STATUS_INVALID = "EVENT_STATUS_INVALID"
    EVENT_NOT_PUBLISHED = "EVENT_NOT_PUBLISHED"
    EVENT_NOT_FINISHED = "EVENT_NOT_FINISHED"
    EVENT_FIELD_LOCKED = "EVENT_FIELD_LOCKED"
    EVENT_TIME_INVALID = "EVENT_TIME_INVALID"
    EVENT_CAPACITY_BELOW_REGISTERED = "EVENT_CAPACITY_BELOW_REGISTERED"
    EVENT_ORGANIZER_UNCHANGED = "EVENT_ORGANIZER_UNCHANGED"
    EVENT_ORGANIZER_INVALID = "EVENT_ORGANIZER_INVALID"
    REGISTRATION_FULL = "REGISTRATION_FULL"
    REGISTRATION_CLOSED = "REGISTRATION_CLOSED"
    REGISTRATION_DUPLICATED = "REGISTRATION_DUPLICATED"
    REGISTRATION_STATUS_INVALID = "REGISTRATION_STATUS_INVALID"
    REGISTRATION_CANCEL_CLOSED = "REGISTRATION_CANCEL_CLOSED"
    CATEGORY_IN_USE = "CATEGORY_IN_USE"
    CATEGORY_INACTIVE = "CATEGORY_INACTIVE"
    CATEGORY_NAME_TAKEN = "CATEGORY_NAME_TAKEN"
    USERNAME_TAKEN = "USERNAME_TAKEN"
    EMAIL_TAKEN = "EMAIL_TAKEN"
    USER_IN_USE = "USER_IN_USE"
    USER_LAST_ADMIN = "USER_LAST_ADMIN"
    USER_SELF_OPERATION = "USER_SELF_OPERATION"
    RATE_LIMITED = "RATE_LIMITED"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    # FastAPI 自身会对方法不允许抛 405；网关层不走统一错误包，但应用层仍需兜底。
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"


DEFAULT_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.AUTH_INVALID_CREDENTIALS: "用户名或密码错误",
    ErrorCode.AUTH_TOKEN_INVALID: "令牌无效",
    ErrorCode.AUTH_TOKEN_EXPIRED: "令牌已过期",
    ErrorCode.AUTH_ACCOUNT_DISABLED: "账号已停用",
    ErrorCode.FORBIDDEN: "无权限执行该操作",
    ErrorCode.NOT_FOUND: "资源不存在",
    ErrorCode.VALIDATION_ERROR: "请求参数校验失败",
    ErrorCode.EVENT_STATUS_INVALID: "当前活动状态不允许该操作",
    ErrorCode.EVENT_NOT_PUBLISHED: "活动未发布",
    ErrorCode.EVENT_NOT_FINISHED: "活动尚未到结束时间",
    ErrorCode.EVENT_FIELD_LOCKED: "活动已发布，该字段不可修改",
    ErrorCode.EVENT_TIME_INVALID: "活动时间不合法",
    ErrorCode.EVENT_CAPACITY_BELOW_REGISTERED: "容量不能小于当前有效报名数",
    ErrorCode.EVENT_ORGANIZER_UNCHANGED: "目标组织者与当前组织者相同",
    ErrorCode.EVENT_ORGANIZER_INVALID: "目标组织者不合法",
    ErrorCode.REGISTRATION_FULL: "活动名额已满",
    ErrorCode.REGISTRATION_CLOSED: "报名已关闭",
    ErrorCode.REGISTRATION_DUPLICATED: "您已报名该活动",
    ErrorCode.REGISTRATION_STATUS_INVALID: "当前报名状态不允许该操作",
    ErrorCode.REGISTRATION_CANCEL_CLOSED: "报名取消窗口已关闭",
    ErrorCode.CATEGORY_IN_USE: "分类已被活动引用，不能删除",
    ErrorCode.CATEGORY_INACTIVE: "分类已停用",
    ErrorCode.CATEGORY_NAME_TAKEN: "分类名称已存在",
    ErrorCode.USERNAME_TAKEN: "用户名已存在",
    ErrorCode.EMAIL_TAKEN: "邮箱已被使用",
    ErrorCode.USER_IN_USE: "用户仍有关联数据，不能删除",
    ErrorCode.USER_LAST_ADMIN: "不能移除最后一个管理员",
    ErrorCode.USER_SELF_OPERATION: "不能对自己执行该操作",
    ErrorCode.RATE_LIMITED: "请求过于频繁，请稍后再试",
    ErrorCode.SERVICE_UNAVAILABLE: "服务暂时不可用",
    ErrorCode.INTERNAL_ERROR: "服务器内部错误",
    ErrorCode.METHOD_NOT_ALLOWED: "请求方法不被允许",
}


class ApiError(Exception):
    """业务错误：由 service/route 抛出，统一转换为错误包。"""

    def __init__(
        self,
        status_code: int,
        code: ErrorCode,
        message: str | None = None,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message or DEFAULT_MESSAGES[code]
        self.details = details
        self.headers = headers
        super().__init__(self.message)


def build_error_body(
    code: ErrorCode | str,
    message: str,
    details: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    """构造 03 §2.2 的错误响应体。"""
    error: dict[str, Any] = {
        "code": str(code),
        "message": message,
        "request_id": request_id or request_id_ctx.get() or "",
    }
    if details is not None:
        error["details"] = details
    return {"error": error}


def _field_errors(exc: RequestValidationError) -> list[dict[str, str]]:
    fields: list[dict[str, str]] = []
    for error in exc.errors():
        loc = [
            part
            for part in error.get("loc", ())
            if part not in ("body", "query", "path", "header")
        ]
        field = ".".join(str(part) for part in loc) or "request"
        message = str(error.get("msg", "参数不合法"))
        if message.startswith("Value error, "):
            message = message[len("Value error, ") :]
        fields.append({"field": field, "message": message})
    return fields


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
        request.state.error_code = str(exc.code)
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_body(exc.code, exc.message, exc.details),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request.state.error_code = str(ErrorCode.VALIDATION_ERROR)
        return JSONResponse(
            status_code=422,
            content=build_error_body(
                ErrorCode.VALIDATION_ERROR,
                DEFAULT_MESSAGES[ErrorCode.VALIDATION_ERROR],
                {"fields": _field_errors(exc)},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = _code_for_http_status(exc.status_code)
        request.state.error_code = str(code)
        detail = exc.detail
        message = detail if isinstance(detail, str) and detail else DEFAULT_MESSAGES[code]
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_body(code, message),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(OperationalError)
    async def _db_operational_error_handler(
        request: Request, exc: OperationalError
    ) -> JSONResponse:
        logger.error("database_unavailable", exc_info=exc)
        request.state.error_code = str(ErrorCode.SERVICE_UNAVAILABLE)
        return JSONResponse(
            status_code=503,
            content=build_error_body(
                ErrorCode.SERVICE_UNAVAILABLE,
                DEFAULT_MESSAGES[ErrorCode.SERVICE_UNAVAILABLE],
            ),
            headers={"Retry-After": "5"},
        )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_exception", exc_info=exc)
        request.state.error_code = str(ErrorCode.INTERNAL_ERROR)
        return JSONResponse(
            status_code=500,
            content=build_error_body(
                ErrorCode.INTERNAL_ERROR,
                DEFAULT_MESSAGES[ErrorCode.INTERNAL_ERROR],
            ),
        )


def _code_for_http_status(status_code: int) -> ErrorCode:
    mapping = {
        401: ErrorCode.AUTH_TOKEN_INVALID,
        403: ErrorCode.FORBIDDEN,
        404: ErrorCode.NOT_FOUND,
        405: ErrorCode.METHOD_NOT_ALLOWED,
        503: ErrorCode.SERVICE_UNAVAILABLE,
    }
    if status_code in mapping:
        return mapping[status_code]
    return ErrorCode.INTERNAL_ERROR if status_code >= 500 else ErrorCode.VALIDATION_ERROR
