"""
Единая точка преобразования доменных ошибок, ошибок валидации и системных сбоев
в стандартизированный JSON-формат API (Таблица 2 и Таблица 3 ЛР #8).
"""

from datetime import datetime, timezone
import logging
from typing import List, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from internal.controller.middleware import get_request_id
from internal.domain.errors import (
    ConflictError,
    DatabaseError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    UnauthorizedError,
)
from internal.dto.schemas import ErrorBody, ErrorDetail, ErrorResponse

logger = logging.getLogger("helpdesk.errors")


def _build_error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: Optional[List[ErrorDetail]] = None,
) -> JSONResponse:
    req_id = getattr(request.state, "request_id", None) or get_request_id()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = ErrorResponse(
        error=ErrorBody(
            code=code,
            message=message,
            details=details,
            requestId=req_id,
            timestamp=ts,
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(exclude_none=True),
        headers={"X-Request-ID": req_id},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Регистрирует обработчики исключений на уровне приложения FastAPI."""

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        is_malformed = any(
            err.get("type") in ("json_invalid", "extra_forbidden", "model_attributes_type")
            for err in errors
        )
        details = []
        for err in errors:
            loc = [str(part) for part in err.get("loc", []) if part not in ("body", "query", "path")]
            field_name = ".".join(loc) if loc else "body"
            details.append(ErrorDetail(field=field_name, issue=err.get("msg", "invalid value")))

        code = "MALFORMED_JSON" if is_malformed else "VALIDATION_ERROR"
        msg = "malformed JSON or unknown field" if is_malformed else "request validation failed"
        return _build_error_response(request, status.HTTP_400_BAD_REQUEST, code, msg, details)

    @app.exception_handler(InvalidInputError)
    async def invalid_input_handler(request: Request, exc: InvalidInputError) -> JSONResponse:
        return _build_error_response(request, status.HTTP_400_BAD_REQUEST, "INVALID_INPUT", str(exc))

    @app.exception_handler(UnauthorizedError)
    async def unauthorized_handler(request: Request, exc: UnauthorizedError) -> JSONResponse:
        return _build_error_response(request, status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", str(exc))

    @app.exception_handler(ForbiddenError)
    async def forbidden_handler(request: Request, exc: ForbiddenError) -> JSONResponse:
        return _build_error_response(request, status.HTTP_403_FORBIDDEN, "FORBIDDEN", str(exc))

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
        return _build_error_response(request, status.HTTP_404_NOT_FOUND, "NOT_FOUND", str(exc))

    @app.exception_handler(ConflictError)
    async def conflict_handler(request: Request, exc: ConflictError) -> JSONResponse:
        return _build_error_response(request, status.HTTP_409_CONFLICT, "CONFLICT", str(exc))

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            415: "UNSUPPORTED_MEDIA_TYPE",
        }
        code = code_map.get(exc.status_code, "HTTP_ERROR")
        return _build_error_response(request, exc.status_code, code, str(exc.detail))

    @app.exception_handler(DatabaseError)
    async def database_error_handler(request: Request, exc: DatabaseError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None) or get_request_id()
        logger.error("requestId=%s DatabaseError: %s", req_id, exc, exc_info=exc.cause)
        return _build_error_response(
            request,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "internal server error",
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None) or get_request_id()
        logger.exception("requestId=%s Unhandled exception: %s", req_id, exc)
        return _build_error_response(
            request,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "internal server error",
        )
