"""Keep each NSE file exactly as downloaded, once, with its checksum."""

import hashlib
from dataclasses import dataclass
from typing import Protocol

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.nse.download import require_zip
from quant.logs import get_logger


class RawStore(Protocol):
    def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None: ...
    def get_bytes(self, key: str) -> bytes: ...


class RawFile(Protocol):
    """Any NSE file kept in raw/: where it came from and where it is stored."""

    @property
    def url(self) -> str: ...
    @property
    def raw_key(self) -> str: ...


@dataclass(frozen=True)
class RawRecord:
    key: str
    url: str
    sha256: str
    bytes: int
    existed: bool


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def store_raw(store: RawStore, file: RawFile, data: bytes) -> RawRecord:
    """Write `data` to the file's raw key, never overwriting.

    Storing the same bytes again is a no-op, so re-running a day changes nothing.
    Different bytes for a stored day raise LAKE_CONFLICT: the original stays.
    Bytes that are not a zip file raise NSE_BAD_RESPONSE and are never written.
    """
    require_zip(data, file.url)
    digest = _sha256(data)
    fields = {LogField.KEY: file.raw_key, LogField.SHA256: digest, LogField.BYTES: len(data)}
    try:
        store.put_bytes(file.raw_key, data, overwrite=False)
    except AppError as err:
        if err.code is not ErrorCode.LAKE_CONFLICT:
            raise
        stored = _sha256(store.get_bytes(file.raw_key))
        if stored != digest:
            detail = (
                f"{file.raw_key} is already stored with checksum {stored[:12]}…, but NSE now serves "
                f"{digest[:12]}…. The original is kept; review before replacing it."
            )
            raise AppError(ErrorCode.LAKE_CONFLICT, detail) from err
        get_logger().info(LogEvent.NSE_RAW_EXISTED, msg=f"{file.raw_key} already stored, unchanged", **fields)
        return RawRecord(file.raw_key, file.url, digest, len(data), existed=True)
    get_logger().info(LogEvent.NSE_RAW_STORED, msg=f"Stored {file.raw_key}", **fields)
    return RawRecord(file.raw_key, file.url, digest, len(data), existed=False)
