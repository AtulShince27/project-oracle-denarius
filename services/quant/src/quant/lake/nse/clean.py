"""Rebuild one year of NSE prices in clean/: raw files in, checked rows out, one Parquet file per year.

For each session: reuse the raw file if the lake has it, else download and store it; parse it.
Rows that fail a check go to quarantine/; they fail the run only above QUARANTINE_FAIL_FRACTION
of the year's rows, and are logged per check either way. Big moves are only counted for
review. The previous clean file is snapshotted before it is replaced, the bucket size is
checked before anything is written, and every rebuild leaves one row in the run log.
Rebuilding a year from the same raw files gives the same rows; only ingested_at is restamped.
"""

import io
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

import pyarrow as pa
import pyarrow.parquet as pq

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.nse.checks import PRICE_CHECKS, big_moves
from quant.lake.nse.constants import (
    CLEAN_JOB,
    CLEAN_PRICES_KEY_TEMPLATE,
    CLEAN_QUARANTINE_KEY_TEMPLATE,
    DATASET_TEMPLATE,
    INGESTED_AT,
    QUARANTINE_FAIL_FRACTION,
)
from quant.lake.nse.parse import parse_bhavcopy
from quant.lake.nse.raw import store_raw
from quant.lake.nse.urls import BhavcopyFile, bhavcopy_file
from quant.lake.quality import apply_checks
from quant.lake.runs import RunRecord, record_run
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.logs import get_logger

__all__ = ["Outcome", "YearResult", "clean_key", "rebuild_year"]

Fetch = Callable[[str], bytes]
# Errors from the lake itself; a day's own problem (no file, unreadable, changed bytes) is not among them.
LAKE_REFUSALS = frozenset(
    {
        ErrorCode.LAKE_ACCESS_DENIED,
        ErrorCode.LAKE_UNAVAILABLE,
        ErrorCode.LAKE_NOT_CONFIGURED,
        ErrorCode.LAKE_STORAGE_FULL,
    }
)


@dataclass(frozen=True)
class YearResult:
    year: int
    outcome: Outcome
    rows_in: int = 0
    rows_out: int = 0
    quarantined: int = 0
    failed_by_check: dict[str, int] = field(default_factory=dict)  # only checks that failed a row
    big_moves: int = 0
    days_missing: list[date] = field(default_factory=list)  # NSE has no file for a calendar session
    days_failed: list[date] = field(default_factory=list)  # a file we could not fetch or read


def clean_key(year: int) -> str:
    return CLEAN_PRICES_KEY_TEMPLATE.format(year=year)


def _parquet(table: pa.Table) -> bytes:
    buffer = io.BytesIO()
    pq.write_table(table, buffer)
    return buffer.getvalue()


def _raw_bytes(store: R2Storage, fetch: Fetch, file: BhavcopyFile) -> bytes:
    try:
        return store.get_bytes(file.raw_key)
    except AppError as err:
        if err.code is not ErrorCode.LAKE_NOT_FOUND:
            raise
    data = fetch(file.url)
    store_raw(store, file, data)
    return data


def _read_days(store: R2Storage, fetch: Fetch, days: Sequence[date]) -> tuple[list[pa.Table], list[date], list[date]]:
    tables: list[pa.Table] = []
    missing: list[date] = []
    failed: list[date] = []
    for day in days:
        file = bhavcopy_file(day)
        try:
            tables.append(parse_bhavcopy(file, _raw_bytes(store, fetch, file)))
        except AppError as err:
            if err.code in LAKE_REFUSALS:
                raise  # the lake itself is refusing or down: stop, never record that as a day missing
            (missing if err.code is ErrorCode.NSE_FILE_MISSING else failed).append(day)
            get_logger().error(
                LogEvent.NSE_CLEAN_DAY_FAILED,
                msg=f"{day}: {err.detail}",
                **{LogField.DAY: day.isoformat(), LogField.CODE: err.code.value},
            )
    return tables, missing, failed


def _guard_size(measure: Callable[[], int]) -> None:
    if assess_size(measure()) is SizeStatus.STOP:
        raise AppError(ErrorCode.LAKE_STORAGE_FULL)


def _write(store: R2Storage, year: int, run_id: str, passed: pa.Table, failed: pa.Table) -> None:
    """Quarantine first, then snapshot and replace clean: failing rows are never lost between the two."""
    try:
        if failed.num_rows:
            quarantine = CLEAN_QUARANTINE_KEY_TEMPLATE.format(run_id=run_id, year=year)
            store.put_bytes(quarantine, _parquet(failed), overwrite=False)
        key = clean_key(year)
        snapshot(store, key, run_id)
        store.put_bytes(key, _parquet(passed))
    except AppError as err:
        detail = (
            f"{year}: writing run {run_id} stopped part-way; check quarantine/, snapshots/ and clean/. {err.detail}"
        )
        raise AppError(err.code, detail) from err


def _finish(store: R2Storage, result: YearResult, run_id: str, started: datetime, checks_failed: int) -> YearResult:
    _log_year(result)  # before the run-log write, so the outcome is visible even if that write fails
    record_run(
        store,
        RunRecord(
            run_id=run_id,
            job=CLEAN_JOB,
            dataset=DATASET_TEMPLATE.format(year=result.year),
            started_at=started,
            finished_at=datetime.now(UTC),
            rows_in=result.rows_in,
            rows_out=result.rows_out,
            checks_failed=checks_failed,
            outcome=result.outcome.value,
        ),
    )
    return result


def _quarantine_note(result: YearResult) -> str:
    if not result.quarantined:
        return ""
    checks = ", ".join(f"{name} {count}" for name, count in result.failed_by_check.items())
    share = result.quarantined / result.rows_in
    return f" ({share:.2%} of {result.rows_in}, limit {QUARANTINE_FAIL_FRACTION:.2%}; by check: {checks})"


def _log_year(result: YearResult) -> None:
    clean = result.outcome is Outcome.SUCCEEDED and not result.quarantined
    log = get_logger().info if clean else get_logger().warning
    log(
        LogEvent.NSE_CLEAN_YEAR_FINISHED,
        msg=(
            f"{result.year}: {result.rows_out} rows kept, {result.quarantined} quarantined{_quarantine_note(result)}, "
            f"{result.big_moves} big moves to review, {len(result.days_missing)} days with no NSE file, "
            f"{len(result.days_failed)} days failed: {result.outcome}"
        ),
        **{LogField.ROWS: result.rows_out, LogField.OUTCOME: result.outcome.value},
    )


def rebuild_year(
    store: R2Storage,
    fetch: Fetch,
    year: int,
    sessions: Sequence[date],
    *,
    run_id: str,
    now: datetime,
    measure: Callable[[], int] | None = None,
) -> YearResult:
    """Rebuild clean prices for `year` from every session in `sessions` (that year's calendar)."""
    if not sessions:
        get_logger().warning(LogEvent.NSE_CLEAN_NO_SESSIONS, msg=f"{year}: no NSE sessions to rebuild; nothing written")
        return YearResult(year, Outcome.FAILED)
    _guard_size(measure or store.total_size)
    tables, missing, failed_days = _read_days(store, fetch, sessions)
    if not tables:
        return _finish(
            store, YearResult(year, Outcome.FAILED, days_missing=missing, days_failed=failed_days), run_id, now, 0
        )
    prices = pa.concat_tables(tables)
    checked = apply_checks(prices, PRICE_CHECKS)
    stamped = checked.passed.append_column(
        INGESTED_AT, pa.array([now] * checked.passed.num_rows, pa.timestamp("us", "UTC"))
    )
    _write(store, year, run_id, stamped, checked.failed)
    too_many = checked.failed.num_rows > QUARANTINE_FAIL_FRACTION * prices.num_rows
    clean_run = not (missing or failed_days or too_many)
    result = YearResult(
        year,
        Outcome.SUCCEEDED if clean_run else Outcome.FAILED,
        rows_in=prices.num_rows,
        rows_out=stamped.num_rows,
        quarantined=checked.failed.num_rows,
        failed_by_check={name: count for name, count in checked.failed_by_check.items() if count},
        big_moves=big_moves(checked.passed).num_rows,
        days_missing=missing,
        days_failed=failed_days,
    )
    return _finish(store, result, run_id, now, sum(checked.failed_by_check.values()))
