"""Request ID + one completion log line per request, like pino-http in the API."""

import re
import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import Request, Response

from quant.constants.http import (
    DURATION_DECIMALS,
    MAX_REQUEST_ID_LENGTH,
    MS_PER_SECOND,
    REQUEST_ID_HEADER,
    REQUEST_ID_PATTERN,
)
from quant.constants.log_events import LogEvent, LogField
from quant.logs import get_logger

_SAFE_ID = re.compile(REQUEST_ID_PATTERN)


def request_id_from(header: str | None) -> str:
    """Honour a caller's id (so the API's reqId flows through) when it is safe; else mint one."""
    if header and len(header) <= MAX_REQUEST_ID_LENGTH and _SAFE_ID.match(header):
        return header
    return str(uuid.uuid4())


async def request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    req_id = request_id_from(request.headers.get(REQUEST_ID_HEADER))
    request.state.request_id = req_id
    structlog.contextvars.bind_contextvars(**{LogField.REQ_ID: req_id})
    started = time.perf_counter()
    try:
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = req_id
        duration = round((time.perf_counter() - started) * MS_PER_SECOND, DURATION_DECIMALS)
        get_logger().info(
            LogEvent.HTTP_COMPLETED,
            msg=f"{request.method} {request.url.path} {response.status_code}",
            **{
                LogField.METHOD: request.method,
                LogField.PATH: request.url.path,
                LogField.STATUS: int(response.status_code),
                LogField.DURATION_MS: duration,
            },
        )
        return response
    finally:
        structlog.contextvars.unbind_contextvars(LogField.REQ_ID)
