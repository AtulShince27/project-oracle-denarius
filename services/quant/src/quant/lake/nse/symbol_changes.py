"""NSE's symbol-change list for the instruments build: today's copy, or a recent stored one.

Each list fetched is kept in raw/ under the day's date (a changed list later the same day is
kept too, under its run id), so raw/ shows exactly what every build used. Only an NSE that
cannot be reached falls back to the latest stored copy, and only if that copy is at most
SYMBOL_CHANGES_MAX_AGE_DAYS old. A moved URL, a block page or a changed layout fails the
build: an old copy would hide them for good. Bytes in a layout we cannot read go to
quarantine/ so the parser can be fixed against them.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.nse.constants import (
    ISO_DATE_LENGTH,
    SYMBOL_CHANGES_MAX_AGE_DAYS,
    SYMBOL_CHANGES_QUARANTINE_TEMPLATE,
    SYMBOL_CHANGES_RAW_TEMPLATE,
    SYMBOL_CHANGES_URL,
)
from quant.lake.nse.identity import Rename
from quant.lake.nse.renames import parse_symbol_changes
from quant.lake.storage import R2Storage
from quant.logs import get_logger

Fetch = Callable[[str], bytes]
RAW_PREFIX = SYMBOL_CHANGES_RAW_TEMPLATE.format(name="").rsplit("/", 1)[0] + "/"
# NSE errors a later run can clear; anything else is a real change at NSE and must fail.
UNREACHABLE = frozenset({ErrorCode.NSE_UNAVAILABLE, ErrorCode.NSE_ACCESS_DENIED})


@dataclass(frozen=True)
class SymbolChanges:
    renames: list[Rename]
    source: str  # NSE's URL, or the raw/ key of the stored copy used


def load_symbol_changes(store: R2Storage, fetch: Fetch, *, now: datetime, run_id: str) -> SymbolChanges:
    try:
        data = fetch(SYMBOL_CHANGES_URL)
    except AppError as err:
        if err.code not in UNREACHABLE:
            raise
        return _stored(store, err, now.date())
    try:
        renames = parse_symbol_changes(data)
    except AppError as err:
        key = SYMBOL_CHANGES_QUARANTINE_TEMPLATE.format(run_id=run_id)
        store.put_bytes(key, data)
        raise AppError(err.code, f"{err.detail}; NSE's file kept at {key}") from err
    _keep(store, data, now.date(), run_id)
    return SymbolChanges(renames, SYMBOL_CHANGES_URL)


def _keep(store: R2Storage, data: bytes, day: date, run_id: str) -> None:
    key = SYMBOL_CHANGES_RAW_TEMPLATE.format(name=f"{day:%Y-%m-%d}")
    try:
        store.put_bytes(key, data, overwrite=False)
        return
    except AppError as err:
        if err.code is not ErrorCode.LAKE_CONFLICT:
            raise
    if store.get_bytes(key) == data:
        get_logger().debug(LogEvent.NSE_INSTRUMENTS_CHANGES_KEPT, msg=f"Symbol-change list already kept at {key}")
        return
    changed = SYMBOL_CHANGES_RAW_TEMPLATE.format(name=f"{day:%Y-%m-%d}_{run_id}")  # "_" sorts after ".csv"
    store.put_bytes(changed, data, overwrite=False)
    get_logger().info(
        LogEvent.NSE_INSTRUMENTS_CHANGES_KEPT,
        msg=f"NSE's symbol-change list changed since {key}; this run's copy kept at {changed}",
        **{LogField.KEY: changed},
    )


def _stored(store: R2Storage, nse_error: AppError, today: date) -> SymbolChanges:
    keys = sorted(key for key, _ in store.list_objects(RAW_PREFIX))
    if not keys:
        raise nse_error
    key = keys[-1]
    age = (today - date.fromisoformat(key.removeprefix(RAW_PREFIX)[:ISO_DATE_LENGTH])).days
    if age > SYMBOL_CHANGES_MAX_AGE_DAYS:
        raise AppError(
            nse_error.code,
            f"{nse_error.detail}; the latest stored copy {key} is {age} days old (limit {SYMBOL_CHANGES_MAX_AGE_DAYS})",
        ) from nse_error
    try:
        renames = parse_symbol_changes(store.get_bytes(key))
    except AppError as err:
        if not err.code.value.startswith("NSE_"):
            raise
        raise AppError(err.code, f"NSE: {nse_error.code.value}; stored {key}: {err.detail}") from err
    get_logger().warning(
        LogEvent.NSE_INSTRUMENTS_STORED_CHANGES,
        msg=f"NSE's symbol-change list unreachable ({nse_error.code.value}); using {key}, {age} days old",
        **{LogField.KEY: key, LogField.CODE: nse_error.code.value},
    )
    return SymbolChanges(renames, key)
