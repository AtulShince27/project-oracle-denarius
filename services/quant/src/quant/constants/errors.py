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
    LAKE_NOT_CONFIGURED = "LAKE_NOT_CONFIGURED"
    LAKE_ACCESS_DENIED = "LAKE_ACCESS_DENIED"
    LAKE_UNAVAILABLE = "LAKE_UNAVAILABLE"
    LAKE_STORAGE_FULL = "LAKE_STORAGE_FULL"
    LAKE_NOT_FOUND = "LAKE_NOT_FOUND"
    LAKE_CONFLICT = "LAKE_CONFLICT"
    LAKE_COPY_NOT_READY = "LAKE_COPY_NOT_READY"
    SYMBOL_NOT_IN_LAKE = "SYMBOL_NOT_IN_LAKE"
    NSE_FILE_MISSING = "NSE_FILE_MISSING"
    NSE_ACCESS_DENIED = "NSE_ACCESS_DENIED"
    NSE_UNAVAILABLE = "NSE_UNAVAILABLE"
    NSE_BAD_RESPONSE = "NSE_BAD_RESPONSE"
    NSE_FORMAT_UNKNOWN = "NSE_FORMAT_UNKNOWN"
    LAKE_OVERRIDE_INVALID = "LAKE_OVERRIDE_INVALID"
    NSE_NO_CLEAN_YEARS = "NSE_NO_CLEAN_YEARS"
    BENCHMARK_CHECK_FAILED = "BENCHMARK_CHECK_FAILED"
    INDEX_MEMBERS_INVALID = "INDEX_MEMBERS_INVALID"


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
    ErrorCode.LAKE_NOT_CONFIGURED: ErrorSpec(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "Lake not configured",
        "R2 settings are missing. Set R2_ACCOUNT_ID, R2_BUCKET and the access keys in .env or the CI environment.",
    ),
    ErrorCode.LAKE_ACCESS_DENIED: ErrorSpec(
        HTTPStatus.FORBIDDEN,
        "Lake access denied",
        "R2 refused this key for the operation. Check the token's permission and bucket scope.",
    ),
    ErrorCode.LAKE_UNAVAILABLE: ErrorSpec(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "Lake unavailable",
        "R2 could not be reached. Check the network and R2_ACCOUNT_ID, then retry.",
    ),
    ErrorCode.LAKE_STORAGE_FULL: ErrorSpec(
        HTTPStatus.INSUFFICIENT_STORAGE,
        "Lake storage limit reached",
        "The bucket is above the 9 GB stop limit. Prune snapshots or quarantine before writing again.",
    ),
    ErrorCode.LAKE_NOT_FOUND: ErrorSpec(
        HTTPStatus.NOT_FOUND,
        "Lake object not found",
        "The object or bucket does not exist. Check R2_BUCKET and the key, or run the job that writes it.",
    ),
    ErrorCode.LAKE_CONFLICT: ErrorSpec(
        HTTPStatus.CONFLICT,
        "Lake object already exists",
        "This object is write-once and already exists. Use a new key instead of overwriting it.",
    ),
    ErrorCode.LAKE_COPY_NOT_READY: ErrorSpec(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "Lake copy not ready",
        "This service has no complete copy of the lake yet. Check the R2 read key, or wait for the first download.",
    ),
    ErrorCode.SYMBOL_NOT_IN_LAKE: ErrorSpec(
        HTTPStatus.NOT_FOUND,
        "Symbol not in the lake",
        "The lake has no NSE share prices for this ticker. It holds shares traded on NSE since 2010.",
    ),
    ErrorCode.NSE_FILE_MISSING: ErrorSpec(
        HTTPStatus.NOT_FOUND,
        "NSE file missing",
        "NSE has no daily file for this date. Check it was a trading day; holidays have no file.",
    ),
    ErrorCode.NSE_ACCESS_DENIED: ErrorSpec(
        HTTPStatus.BAD_GATEWAY,
        "NSE refused the download",
        "NSE's archive refused this request. If it only fails from the cloud, run the India step from the Mac.",
    ),
    ErrorCode.NSE_UNAVAILABLE: ErrorSpec(
        HTTPStatus.GATEWAY_TIMEOUT,
        "NSE unavailable",
        "NSE's archive did not answer after several tries. Retry later; the job catches up on its own.",
    ),
    ErrorCode.NSE_BAD_RESPONSE: ErrorSpec(
        HTTPStatus.BAD_GATEWAY,
        "NSE sent something unusable",
        "NSE answered, but not with the expected zip file (often a block or error page). Nothing was stored.",
    ),
    ErrorCode.NSE_FORMAT_UNKNOWN: ErrorSpec(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "NSE file not understood",
        "The file does not match a known bhavcopy layout. Check whether NSE changed the format; nothing was loaded.",
    ),
    ErrorCode.LAKE_OVERRIDE_INVALID: ErrorSpec(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "Owner's override not usable",
        "An entry in one of the owner's override files is malformed or does not fit the lake. Fix it and rebuild.",
    ),
    ErrorCode.NSE_NO_CLEAN_YEARS: ErrorSpec(
        HTTPStatus.CONFLICT,
        "No clean NSE prices yet",
        "The lake has no clean NSE price years to build instruments from. Run lake nse-backfill first.",
    ),
    ErrorCode.BENCHMARK_CHECK_FAILED: ErrorSpec(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "Benchmark data failed its checks",
        "The index series disagrees with our calendar, the stored values or itself. Nothing was written; review it.",
    ),
    ErrorCode.INDEX_MEMBERS_INVALID: ErrorSpec(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "Index member list not usable",
        "nse/index_changes.toml is malformed, names a ticker that does not fit, or misses a change. Fix and rebuild.",
    ),
}
