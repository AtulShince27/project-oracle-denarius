"""AppError and RFC 9457 Problem Details, mirroring apps/api/shared/errors."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from quant.constants.errors import (
    ERROR_CATALOGUE,
    PROBLEM_CONTENT_TYPE,
    PROBLEM_TYPE_PREFIX,
    SERVER_ERROR_STATUS,
    ErrorCode,
)
from quant.constants.http import REQUEST_ID_HEADER
from quant.constants.log_events import LogEvent, LogField
from quant.logs import get_logger

STATUS_TO_CODE = {404: ErrorCode.ROUTE_NOT_FOUND, 405: ErrorCode.METHOD_NOT_ALLOWED}


class AppError(Exception):
    """An expected failure with a catalogued code. Raise this instead of bare Exception."""

    def __init__(self, code: ErrorCode, detail: str | None = None, errors: Any = None) -> None:
        self.code = code
        self.spec = ERROR_CATALOGUE[code]
        self.detail = detail or self.spec.detail
        self.errors = errors
        super().__init__(self.detail)


def to_problem(err: AppError, request: Request) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": f"{PROBLEM_TYPE_PREFIX}{err.code.lower().replace('_', '-')}",
        "title": err.spec.title,
        "status": int(err.spec.status),
        "detail": err.detail,
        "instance": request.url.path,
        "code": err.code.value,
        "requestId": getattr(request.state, "request_id", None),
    }
    if err.errors is not None:
        body["errors"] = err.errors
    return body


def _respond(err: AppError, request: Request) -> JSONResponse:
    log = get_logger()
    fields = {LogField.CODE: err.code.value, LogField.STATUS: int(err.spec.status)}
    if err.spec.status >= SERVER_ERROR_STATUS:
        log.error(LogEvent.HTTP_FAILED, msg=f"{request.method} {request.url.path} failed", **fields)
    else:
        log.warning(LogEvent.HTTP_REJECTED, msg=f"{request.method} {request.url.path} rejected", **fields)
    headers = {REQUEST_ID_HEADER: str(getattr(request.state, "request_id", ""))}
    return JSONResponse(
        to_problem(err, request), status_code=err.spec.status, media_type=PROBLEM_CONTENT_TYPE, headers=headers
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> JSONResponse:
        return _respond(exc, request)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return _respond(AppError(ErrorCode.VALIDATION_FAILED, errors=errors), request)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _respond(AppError(STATUS_TO_CODE.get(exc.status_code, ErrorCode.INTERNAL)), request)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        get_logger().exception(LogEvent.HTTP_FAILED, msg="Unhandled exception", error=repr(exc))
        return _respond(AppError(ErrorCode.INTERNAL), request)
