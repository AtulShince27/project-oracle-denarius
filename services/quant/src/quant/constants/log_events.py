"""Log event names and field keys. Field keys match the Node API so logs can be joined."""

from enum import StrEnum


class LogEvent(StrEnum):
    APP_STARTED = "app.started"
    APP_STOPPING = "app.stopping"
    HTTP_COMPLETED = "http.request.completed"
    HTTP_REJECTED = "http.request.rejected"
    HTTP_FAILED = "http.request.failed"
    CALENDAR_HOLIDAYS_UNCONFIRMED = "calendar.holidays.unconfirmed"
    LAKE_PUT_SUCCEEDED = "lake.r2.put.succeeded"
    LAKE_GET_SUCCEEDED = "lake.r2.get.succeeded"
    LAKE_DELETE_SUCCEEDED = "lake.r2.delete.succeeded"
    LAKE_LIST_SUCCEEDED = "lake.r2.list.succeeded"
    LAKE_RUN_RECORDED = "lake.run.recorded"
    LAKE_ROWS_QUARANTINED = "lake.rows.quarantined"
    LAKE_CHECK_PASSED = "lake.connection.check_passed"
    LAKE_CHECK_FAILED = "lake.connection.check_failed"
    LAKE_SIZE_MEASURED = "lake.size.measured"
    LAKE_SIZE_FAILED = "lake.size.failed"
    NSE_DOWNLOAD_SUCCEEDED = "lake.nse.download.succeeded"
    NSE_DOWNLOAD_RETRYING = "lake.nse.download.retrying"
    NSE_RAW_STORED = "lake.nse.raw.stored"
    NSE_RAW_EXISTED = "lake.nse.raw.existed"
    NSE_PROBE_SUCCEEDED = "lake.nse.probe.succeeded"
    NSE_PROBE_FAILED = "lake.nse.probe.failed"
    NSE_PARSE_SUCCEEDED = "lake.nse.parse.succeeded"
    NSE_LINK_SUCCEEDED = "lake.nse.link.succeeded"
    NSE_LINK_DAY_FAILED = "lake.nse.link.day_failed"
    NSE_LINK_REVIEW_NEEDED = "lake.nse.link.review_needed"
    NSE_LINK_PARTIAL = "lake.nse.link.partial"
    NSE_LINK_NO_SESSIONS = "lake.nse.link.no_sessions"
    NSE_LINK_RENAMES_FAILED = "lake.nse.link.renames_failed"
    NSE_CLEAN_DAY_FAILED = "lake.nse.clean.day_failed"
    NSE_CLEAN_YEAR_FINISHED = "lake.nse.clean.year_finished"
    NSE_CLEAN_STOPPED = "lake.nse.clean.stopped"
    LAKE_SNAPSHOTS_PRUNED = "lake.snapshots.pruned"


class LogField(StrEnum):
    EVENT = "event"
    REQ_ID = "reqId"
    DURATION_MS = "durationMs"
    SOURCE = "source"
    OUTCOME = "outcome"
    CODE = "code"
    METHOD = "method"
    PATH = "path"
    STATUS = "status"
    KEY = "key"
    BYTES = "bytes"
    ROWS = "rows"
    ACCESS = "access"
    REASON = "reason"
    MARKET = "market"
    URL = "url"
    SHA256 = "sha256"
    ATTEMPT = "attempt"
    DAY = "day"


class Outcome(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


SERVICE_NAME = "quant"
