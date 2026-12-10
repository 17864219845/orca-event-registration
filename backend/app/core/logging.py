"""结构化日志与请求上下文（依据 01 §8.1、03 §1）。

日志为 JSON 行输出到 stdout，字段包含
``ts/level/request_id/user_id/method/path/status/duration_ms/error_code``。
"""

from __future__ import annotations

import json
import logging
import re
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-Id"
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)
client_ip_ctx: ContextVar[str | None] = ContextVar("client_ip", default=None)
user_id_ctx: ContextVar[str | None] = ContextVar("user_id", default=None)

_CTX_FIELDS = {
    "request_id": request_id_ctx,
    "user_id": user_id_ctx,
}
_LOG_FIELDS = (
    "request_id",
    "user_id",
    "method",
    "path",
    "status",
    "duration_ms",
    "error_code",
)


class JsonFormatter(logging.Formatter):
    """把日志记录渲染为单行 JSON。"""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in _LOG_FIELDS:
            value = getattr(record, field, None)
            if value is None and field in _CTX_FIELDS:
                value = _CTX_FIELDS[field].get()
            if value is not None:
                payload[field] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    """配置根 logger 为 JSON 输出到 stdout（容器日志驱动收集）。"""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level.upper())

    # uvicorn 的访问日志与我们的请求日志重复；保留错误日志即可。
    logging.getLogger("uvicorn.access").disabled = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def resolve_request_id(header_value: str | None) -> str:
    """合法客户端值优先，否则生成 UUID（03 §1）。"""
    if header_value and _REQUEST_ID_RE.match(header_value):
        return header_value
    return str(uuid.uuid4())


def resolve_client_ip(request: Request) -> str | None:
    """取 X-Forwarded-For 最左值，否则回落直接连接地址（02 §5.5）。"""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    if request.client is not None:
        return request.client.host
    return None


class RequestContextMiddleware(BaseHTTPMiddleware):
    """生成/透传 X-Request-Id，写入上下文变量并记录请求结构化日志。"""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        client_ip = resolve_client_ip(request)
        request.state.request_id = request_id

        req_token = request_id_ctx.set(request_id)
        ip_token = client_ip_ctx.set(client_ip)
        user_token = user_id_ctx.set(None)

        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            error_code = getattr(request.state, "error_code", None)
            user_id = getattr(request.state, "user_id", None) or user_id_ctx.get()
            get_logger("app.request").info(
                "http_request",
                extra={
                    "user_id": user_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": status_code,
                    "duration_ms": duration_ms,
                    "error_code": error_code,
                },
            )
            request_id_ctx.reset(req_token)
            client_ip_ctx.reset(ip_token)
            user_id_ctx.reset(user_token)
