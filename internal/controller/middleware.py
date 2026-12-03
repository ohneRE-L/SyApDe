"""
Middleware для:
1) генерации/проброса идентификатора запроса X-Request-ID;
2) структурированного журналирования HTTP-запросов (Access Logging)
   без раскрытия паролей, токенов и заголовка Authorization.
"""

from contextvars import ContextVar
import json
import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")
access_logger = logging.getLogger("helpdesk.access")


def get_request_id() -> str:
    return _request_id_ctx.get() or str(uuid.uuid4())


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Присваивает каждому запросу уникальный X-Request-ID и возвращает его в ответе."""

    async def dispatch(self, request: Request, call_next) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = req_id
        token = _request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            _request_id_ctx.reset(token)


class AccessLogMiddleware(BaseHTTPMiddleware):
    """Пишет структурированную JSON-запись о каждом обработанном HTTP-запросе."""

    async def dispatch(self, request: Request, call_next) -> Response:
        start_ns = time.perf_counter_ns()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            latency_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000, 2)
            req_id = getattr(request.state, "request_id", None) or get_request_id()
            user_id = getattr(request.state, "user_id", None)
            record = {
                "requestId": req_id,
                "method": request.method,
                "path": request.url.path,
                "status": status_code,
                "latency_ms": latency_ms,
                "userId": user_id,
            }
            access_logger.info(json.dumps(record, ensure_ascii=False))
