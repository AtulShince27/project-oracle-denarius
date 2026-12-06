"""Log event names and field keys. Field keys match the Node API so logs can be joined."""

from enum import StrEnum


class LogEvent(StrEnum):
    APP_STARTED = "app.started"
    APP_STOPPING = "app.stopping"
    HTTP_COMPLETED = "http.request.completed"
    HTTP_REJECTED = "http.request.rejected"
    HTTP_FAILED = "http.request.failed"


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


class Outcome(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


SERVICE_NAME = "quant"
