"""Error catalogue, shared in spirit with apps/api/constants/errors.ts."""

from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus

PROBLEM_TYPE_PREFIX = "urn:oracle-denarius:problem:"
PROBLEM_CONTENT_TYPE = "application/problem+json"
SERVER_ERROR_STATUS = HTTPStatus.INTERNAL_SERVER_ERROR


class ErrorCode(StrEnum):
    VALIDATION_FAILED = "VALIDATION_FAILED"
    ROUTE_NOT_FOUND = "ROUTE_NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    INTERNAL = "INTERNAL"


@dataclass(frozen=True)
class ErrorSpec:
    status: HTTPStatus
    title: str
    detail: str


ERROR_CATALOGUE: dict[ErrorCode, ErrorSpec] = {
    ErrorCode.VALIDATION_FAILED: ErrorSpec(
        HTTPStatus.BAD_REQUEST, "Validation failed", "The request did not match what this endpoint accepts."
    ),
    ErrorCode.ROUTE_NOT_FOUND: ErrorSpec(HTTPStatus.NOT_FOUND, "Route not found", "No endpoint exists at this path."),
    ErrorCode.METHOD_NOT_ALLOWED: ErrorSpec(
        HTTPStatus.METHOD_NOT_ALLOWED, "Method not allowed", "This endpoint does not accept that HTTP method."
    ),
    ErrorCode.INTERNAL: ErrorSpec(
        SERVER_ERROR_STATUS, "Internal error", "Something went wrong on our side. The error has been logged."
    ),
}
