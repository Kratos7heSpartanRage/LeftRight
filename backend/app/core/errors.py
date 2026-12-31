"""RFC 7807 ``application/problem+json`` errors."""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = structlog.get_logger()


class AppError(Exception):
    """Domain error rendered as a problem document."""

    def __init__(self, status: int, error_code: str, detail: str, **extra: Any) -> None:
        super().__init__(detail)
        self.status = status
        self.error_code = error_code
        self.detail = detail
        self.extra = extra


def problem_body(
    request: Request, status: int, error_code: str, detail: str, **extra: Any
) -> dict[str, Any]:
    body = {
        "type": f"urn:spend-it-right:error:{error_code.lower()}",
        "title": error_code.replace("_", " ").title(),
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "error_code": error_code,
        "request_id": getattr(request.state, "request_id", None),
        **extra,
    }
    encoded: dict[str, Any] = jsonable_encoder(body)
    return encoded


def problem(
    request: Request, status: int, error_code: str, detail: str, **extra: Any
) -> JSONResponse:
    return JSONResponse(
        problem_body(request, status, error_code, detail, **extra),
        status_code=status,
        media_type="application/problem+json",
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return problem(request, exc.status, exc.error_code, exc.detail, **exc.extra)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return problem(
            request, 422, "REQUEST_VALIDATION_FAILED", "Request is invalid.", errors=errors
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return problem(request, exc.status_code, "HTTP_ERROR", str(exc.detail))

    async def _database(request: Request, exc: Exception) -> JSONResponse:
        log.error("database_unavailable", error=type(exc).__name__)
        return problem(
            request, 503, "DATABASE_UNAVAILABLE", "The database is waking up. Retry shortly."
        )

    for db_exc in (OperationalError, InterfaceError, ConnectionRefusedError):
        app.add_exception_handler(db_exc, _database)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", error=type(exc).__name__)
        return problem(request, 500, "INTERNAL_ERROR", "Unexpected error. Quote the request_id.")
