"""Rebuild clean/instruments/market=IN/ from every clean price year: one stable id per company.

Reads the identity columns of each clean year, NSE's symbol-change list (nse/symbol_changes.py)
and the owner's overrides, links them (nse/instruments.py) and writes three tables:
history (ticker, series and ISIN per company over time), instruments (first and last day)
and reviews (what the rules would not decide). Snapshots, the size guard and the run log
follow the same rules as the price files. Every failure raises with its catalogue code; the
caller (nse/backfill.py) logs it once and records the failed run.
"""

import io
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.calendars import sessions_between
from quant.lake.constants import Market
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.nse.constants import (
    CLEAN_PRICES_PREFIX,
    INSTRUMENTS_DATASET,
    INSTRUMENTS_JOB,
    INSTRUMENTS_KEY_TEMPLATE,
)
from quant.lake.nse.instruments import LinkResult, link
from quant.lake.nse.listings import IDENTITY_COLUMNS, listings_from_prices
from quant.lake.nse.overrides import LinkOverride
from quant.lake.nse.symbol_changes import load_symbol_changes
from quant.lake.runs import RunRecord, record_run
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.logs import get_logger

Fetch = Callable[[str], bytes]
HISTORY_KEY = INSTRUMENTS_KEY_TEMPLATE.format(table="history")
INSTRUMENTS_KEY = INSTRUMENTS_KEY_TEMPLATE.format(table="instruments")
REVIEWS_KEY = INSTRUMENTS_KEY_TEMPLATE.format(table="reviews")


_HISTORY_FIELDS: list["pa.Field[Any]"] = [
    pa.field("instrument_id", pa.string()),
    pa.field("symbol", pa.string()),
    pa.field("isin", pa.string()),
    pa.field("valid_from", pa.date32()),
    pa.field("valid_to", pa.date32()),
    pa.field("series", pa.string()),
]
_INSTRUMENT_FIELDS: list["pa.Field[Any]"] = [
    pa.field("instrument_id", pa.string()),
    pa.field("first_date", pa.date32()),
    pa.field("last_date", pa.date32()),
]
_REVIEW_FIELDS: list["pa.Field[Any]"] = [pa.field("kind", pa.string()), pa.field("detail", pa.string())]
HISTORY_SCHEMA = pa.schema(_HISTORY_FIELDS)
INSTRUMENT_SCHEMA = pa.schema(_INSTRUMENT_FIELDS)
REVIEW_SCHEMA = pa.schema(_REVIEW_FIELDS)


@dataclass(frozen=True)
class TableResult:
    outcome: Outcome
    instruments: int = 0
    reviews: dict[str, int] = field(default_factory=dict)


def _clean_years(store: R2Storage) -> list[pa.Table]:
    keys = sorted(key for key, _ in store.list_objects(CLEAN_PRICES_PREFIX) if key.endswith(".parquet"))
    return [pq.read_table(io.BytesIO(store.get_bytes(key)), columns=IDENTITY_COLUMNS) for key in keys]


def _parquet(rows: Sequence[object], schema: pa.Schema) -> bytes:
    buffer = io.BytesIO()
    records = [asdict(row) for row in rows]  # type: ignore[call-overload]  # rows are dataclass instances
    pq.write_table(pa.Table.from_pylist(records, schema=schema), buffer)
    return buffer.getvalue()


def _write(store: R2Storage, result: LinkResult, run_id: str) -> None:
    """Snapshot all three tables before replacing any, so a restore always has a matching set."""
    tables: dict[str, tuple[Sequence[object], pa.Schema]] = {
        HISTORY_KEY: (result.history, HISTORY_SCHEMA),
        INSTRUMENTS_KEY: (result.instruments, INSTRUMENT_SCHEMA),
        REVIEWS_KEY: (result.reviews, REVIEW_SCHEMA),
    }
    for key in tables:
        snapshot(store, key, run_id)
    written: list[str] = []
    try:
        for key, (rows, schema) in tables.items():
            store.put_bytes(key, _parquet(rows, schema))
            written.append(key)
    except AppError as err:
        raise AppError(
            err.code,
            f"instruments: run {run_id} stopped part-way after {', '.join(written) or 'nothing'}; "
            f"the tables may disagree, restore all three from snapshots/{run_id}/. {err.detail}",
        ) from err


def build_instruments(
    store: R2Storage,
    fetch: Fetch,
    *,
    run_id: str,
    now: datetime,
    overrides: Sequence[LinkOverride],
    measure: Callable[[], int] | None = None,
) -> TableResult:
    """Build and write the three tables; any failure raises with its catalogue code (the caller logs it)."""
    if assess_size((measure or store.total_size)()) is SizeStatus.STOP:
        raise AppError(ErrorCode.LAKE_STORAGE_FULL)
    years = _clean_years(store)
    if not years:
        raise AppError(ErrorCode.NSE_NO_CLEAN_YEARS)
    changes = load_symbol_changes(store, fetch, now=now, run_id=run_id)
    listings, seen = listings_from_prices(years)
    result = link(listings, sessions_between(Market.INDIA, seen[0], seen[-1]), changes.renames, overrides)
    _write(store, result, run_id)
    kinds = dict(sorted(Counter(review.kind.value for review in result.reviews).items()))
    get_logger().info(  # before the run-log write, so the outcome is visible even if that write fails
        LogEvent.NSE_INSTRUMENTS_SUCCEEDED,
        msg=(
            f"{len(result.instruments)} instruments from {len(listings)} listings in {len(years)} years; "
            f"{len(result.reviews)} to review {kinds or ''}, {len(overrides)} owner overrides; "
            f"symbol changes from {changes.source}"
        ),
        **{LogField.ROWS: len(result.instruments), LogField.OUTCOME: Outcome.SUCCEEDED.value},
    )
    record_instruments_run(
        store,
        run_id=run_id,
        started=now,
        outcome=Outcome.SUCCEEDED,
        counts=(len(listings), len(result.instruments), len(result.reviews)),
    )
    return TableResult(Outcome.SUCCEEDED, len(result.instruments), kinds)


def record_instruments_run(
    store: R2Storage, *, run_id: str, started: datetime, outcome: Outcome, counts: tuple[int, int, int] = (0, 0, 0)
) -> None:
    rows_in, rows_out, reviews = counts
    record_run(
        store,
        RunRecord(
            run_id=run_id,
            job=INSTRUMENTS_JOB,
            dataset=INSTRUMENTS_DATASET,
            started_at=started,
            finished_at=datetime.now(UTC),
            rows_in=rows_in,
            rows_out=rows_out,
            checks_failed=reviews,
            outcome=outcome.value,
        ),
    )
