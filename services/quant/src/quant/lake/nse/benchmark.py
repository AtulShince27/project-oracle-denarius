"""Keep clean/benchmarks/nifty50.parquet: the Nifty 50's price and total return, from 2006.

Indian picks are measured against the total-return column (owner's targets, 2026-12-13). The first
run takes the whole history; later runs ask for the last BENCHMARK_OVERLAP_DAYS plus what is new.
The backfill and the update run it after the prices, so the same size check and key cover it.

Nothing is written unless every check passes: the days are exactly our calendar's sessions
(Muhurat days are left out, as in the prices), stored values have not changed at the source, and
the total return never falls behind the price. Only the latest session may be missing: the site
may post it later in the evening, and the next run adds it.
"""

import io
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.calendars import sessions_between
from quant.lake.constants import MUHURAT_SESSIONS, Market
from quant.lake.nse.constants import (
    BENCHMARK_DATASET,
    BENCHMARK_JOB,
    BENCHMARK_KEY,
    BENCHMARK_OVERLAP_DAYS,
    BENCHMARK_RAW_TEMPLATE,
    BENCHMARK_SOURCE,
    BENCHMARK_START,
    BENCHMARK_VALUE_TOLERANCE,
    INGESTED_AT,
    TOTAL_RETURN_SLACK,
)
from quant.lake.nse.index_series import IndexFetch, Series, Values, parse_series
from quant.lake.runs import RunRecord, record_run
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.logs import get_logger

__all__ = ["BENCHMARK_KEY", "update_benchmark"]

Days = dict[date, dict[str, Any]]
_VALUE_COLUMNS = ("open", "high", "low", "close", "total_return", "net_total_return")
_FIELDS: list["pa.Field[Any]"] = [
    pa.field("date", pa.date32()),
    *(pa.field(name, pa.float64()) for name in _VALUE_COLUMNS),
    pa.field("source", pa.string()),
    pa.field(INGESTED_AT, pa.timestamp("us", "UTC")),
]
BENCHMARK_SCHEMA = pa.schema(_FIELDS)


def update_benchmark(store: R2Storage, fetch: IndexFetch, latest: date, *, run_id: str, now: datetime) -> None:
    """Bring the benchmark up to `latest`; any failure raises with its code and writes no table."""
    stored = _stored(store)
    newest = max(stored, default=None)
    if newest is not None and newest >= latest:
        return
    first = BENCHMARK_START if newest is None else newest - timedelta(days=BENCHMARK_OVERLAP_DAYS)
    price, total = (_download(store, fetch, series, (first, latest), run_id) for series in Series)
    found = _sessions_only(price, total, first, latest)
    _check_unchanged(stored, found)
    stamp = {"source": BENCHMARK_SOURCE, INGESTED_AT: now}
    added = {day: {"date": day, **values, **stamp} for day, values in found.items() if day not in stored}
    if latest not in found:
        get_logger().warning(
            LogEvent.NSE_BENCHMARK_NOT_PUBLISHED,
            msg=f"NSE Indices has not posted the Nifty 50 for {latest} yet; the next run adds it",
            **{LogField.DAY: latest.isoformat()},
        )
    if not added:
        return
    merged = dict(sorted({**stored, **added}.items()))
    _check_total_return(merged)
    _write(store, merged, run_id)
    get_logger().info(
        LogEvent.NSE_BENCHMARK_SUCCEEDED,
        msg=f"Nifty 50 benchmark: {len(added)} sessions added, {len(merged)} in all, to {max(merged)}",
        **{LogField.ROWS: len(merged), LogField.OUTCOME: Outcome.SUCCEEDED.value},
    )
    _record(store, run_id, now, rows_in=len(found), rows_out=len(merged))


def _stored(store: R2Storage) -> Days:
    try:
        data = store.get_bytes(BENCHMARK_KEY)
    except AppError as err:
        if err.code is ErrorCode.LAKE_NOT_FOUND:
            return {}
        raise
    return {row["date"]: row for row in pq.read_table(io.BytesIO(data)).to_pylist()}


def _download(
    store: R2Storage, fetch: IndexFetch, series: Series, span: tuple[date, date], run_id: str
) -> dict[date, Values]:
    """Fetch and read one series; a readable answer is kept in raw/ exactly as it came."""
    first, last = span
    data = fetch(series, first, last)
    parsed = parse_series(series, data)
    key = BENCHMARK_RAW_TEMPLATE.format(series=series, yyyy=last.year, first=first, last=last, run_id=run_id)
    store.put_bytes(key, data, overwrite=False)
    return parsed


def _sessions_only(
    price: dict[date, Values], total: dict[date, Values], first: date, latest: date
) -> dict[date, Values]:
    """Both series joined by day, after checking their days against our calendar."""
    muhurat = MUHURAT_SESSIONS[Market.INDIA]
    sessions = set(sessions_between(Market.INDIA, first, latest))
    if extra := (price.keys() | total.keys()) - sessions - muhurat:
        raise _failed(f"the index traded on {_list(extra)}, which our calendar does not have as sessions")
    both = {day: {**price[day], **total[day]} for day in price.keys() & total.keys() if day not in muhurat}
    if missing := sessions - both.keys() - {latest}:
        raise _failed(f"the price or total-return series has no value for {_list(missing)}")
    return both


def _check_unchanged(stored: Days, found: dict[date, Values]) -> None:
    changed = {
        day
        for day in stored.keys() & found.keys()
        if any(abs(stored[day][name] - found[day][name]) > BENCHMARK_VALUE_TOLERANCE for name in _VALUE_COLUMNS)
    }
    if changed:
        raise _failed(f"NSE Indices now gives other values for {_list(changed)}; the stored ones are kept, review them")


def _check_total_return(days: Days) -> None:
    """Dividends only ever add: a total return growing slower than the price means a bad value."""
    behind = [
        day
        for (_, old), (day, new) in pairwise(days.items())
        if new["total_return"] / old["total_return"] < new["close"] / old["close"] - TOTAL_RETURN_SLACK
    ]
    if behind:
        raise _failed(f"the total return falls behind the price on {_list(behind)}")


def _write(store: R2Storage, days: Days, run_id: str) -> None:
    buffer = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(list(days.values()), schema=BENCHMARK_SCHEMA), buffer)
    snapshot(store, BENCHMARK_KEY, run_id)
    store.put_bytes(BENCHMARK_KEY, buffer.getvalue())


def _record(store: R2Storage, run_id: str, started: datetime, *, rows_in: int, rows_out: int) -> None:
    record_run(
        store,
        RunRecord(
            run_id=run_id,
            job=BENCHMARK_JOB,
            dataset=BENCHMARK_DATASET,
            started_at=started,
            finished_at=datetime.now(UTC),
            rows_in=rows_in,
            rows_out=rows_out,
            checks_failed=0,
            outcome=Outcome.SUCCEEDED.value,
        ),
    )


def _list(days: Iterable[date]) -> str:
    return ", ".join(day.isoformat() for day in sorted(days))


def _failed(what: str) -> AppError:
    return AppError(ErrorCode.BENCHMARK_CHECK_FAILED, f"Nifty 50 benchmark: {what}")
