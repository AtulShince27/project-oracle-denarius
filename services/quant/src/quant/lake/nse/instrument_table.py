"""Rebuild clean/instruments/market=IN/ from every clean price year: one stable id per company.

Reads the identity columns of each clean year, NSE's symbol-change list (downloaded and kept
in raw/ with the day's date; if NSE is unreachable, the latest stored copy is used) and the
owner's overrides, links them (nse/instruments.py) and writes three tables:
history (ticker, series and ISIN per company over time), instruments (first and last day)
and reviews (what the rules would not decide). Snapshots, the size guard and the run log
follow the same rules as the price files. An override that names no listing stops the build.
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
    SYMBOL_CHANGES_RAW_TEMPLATE,
    SYMBOL_CHANGES_URL,
)
from quant.lake.nse.identity import Rename
from quant.lake.nse.instruments import LinkResult, link
from quant.lake.nse.listings import IDENTITY_COLUMNS, listings_from_prices
from quant.lake.nse.overrides import LinkOverride
from quant.lake.nse.renames import parse_symbol_changes
from quant.lake.runs import RunRecord, record_run
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.logs import get_logger

Fetch = Callable[[str], bytes]
HISTORY_KEY = INSTRUMENTS_KEY_TEMPLATE.format(table="history")
INSTRUMENTS_KEY = INSTRUMENTS_KEY_TEMPLATE.format(table="instruments")
REVIEWS_KEY = INSTRUMENTS_KEY_TEMPLATE.format(table="reviews")
SYMBOL_CHANGES_RAW_PREFIX = SYMBOL_CHANGES_RAW_TEMPLATE.format(day="").rsplit("/", 1)[0] + "/"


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


def _symbol_changes(store: R2Storage, fetch: Fetch, now: datetime) -> list[Rename]:
    """Today's list from NSE, kept in raw/; if NSE is unreachable, the latest stored copy."""
    try:
        data = fetch(SYMBOL_CHANGES_URL)
        renames = parse_symbol_changes(data)
        key = SYMBOL_CHANGES_RAW_TEMPLATE.format(day=f"{now:%Y-%m-%d}")
        try:
            store.put_bytes(key, data, overwrite=False)
        except AppError as err:
            if err.code is not ErrorCode.LAKE_CONFLICT:
                raise  # already stored today is fine; anything else is the lake refusing
        return renames
    except AppError as err:
        if err.code.value.startswith("LAKE_"):
            raise
        stored = sorted(key for key, _ in store.list_objects(SYMBOL_CHANGES_RAW_PREFIX))
        if not stored:
            raise
        get_logger().warning(
            LogEvent.NSE_INSTRUMENTS_STORED_CHANGES,
            msg=f"NSE's symbol-change list unavailable ({err.code.value}); using {stored[-1]}",
            **{LogField.KEY: stored[-1], LogField.CODE: err.code.value},
        )
        return parse_symbol_changes(store.get_bytes(stored[-1]))


def _parquet(rows: Sequence[object], schema: pa.Schema) -> bytes:
    buffer = io.BytesIO()
    records = [asdict(row) for row in rows]  # type: ignore[call-overload]  # rows are dataclass instances
    pq.write_table(pa.Table.from_pylist(records, schema=schema), buffer)
    return buffer.getvalue()


def _write(store: R2Storage, result: LinkResult, run_id: str) -> None:
    tables: dict[str, tuple[Sequence[object], pa.Schema]] = {
        HISTORY_KEY: (result.history, HISTORY_SCHEMA),
        INSTRUMENTS_KEY: (result.instruments, INSTRUMENT_SCHEMA),
        REVIEWS_KEY: (result.reviews, REVIEW_SCHEMA),
    }
    for key, (rows, schema) in tables.items():
        snapshot(store, key, run_id)
        store.put_bytes(key, _parquet(rows, schema))


def _failed(reason: str) -> TableResult:
    get_logger().error(LogEvent.NSE_INSTRUMENTS_FAILED, msg=f"Instruments not rebuilt: {reason}")
    return TableResult(Outcome.FAILED)


def build_instruments(
    store: R2Storage,
    fetch: Fetch,
    *,
    run_id: str,
    now: datetime,
    overrides: Sequence[LinkOverride],
    measure: Callable[[], int] | None = None,
) -> TableResult:
    if assess_size((measure or store.total_size)()) is SizeStatus.STOP:
        raise AppError(ErrorCode.LAKE_STORAGE_FULL)
    years = _clean_years(store)
    if not years:
        return _failed("no clean price years in the lake yet")
    try:
        renames = _symbol_changes(store, fetch, now)
    except AppError as err:
        if err.code.value.startswith("LAKE_"):
            raise
        return _failed(f"no symbol-change list from NSE or raw/ ({err.detail})")
    listings, seen = listings_from_prices(years)
    result = link(listings, sessions_between(Market.INDIA, seen[0], seen[-1]), renames, overrides)
    _write(store, result, run_id)
    kinds = dict(sorted(Counter(review.kind.value for review in result.reviews).items()))
    record_run(
        store,
        RunRecord(
            run_id=run_id,
            job=INSTRUMENTS_JOB,
            dataset=INSTRUMENTS_DATASET,
            started_at=now,
            finished_at=datetime.now(UTC),
            rows_in=len(listings),
            rows_out=len(result.instruments),
            checks_failed=len(result.reviews),
            outcome=Outcome.SUCCEEDED.value,
        ),
    )
    get_logger().info(
        LogEvent.NSE_INSTRUMENTS_SUCCEEDED,
        msg=(
            f"{len(result.instruments)} instruments from {len(listings)} listings in {len(years)} years; "
            f"{len(result.reviews)} to review {kinds or ''}, {len(overrides)} owner overrides"
        ),
        **{LogField.ROWS: len(result.instruments)},
    )
    return TableResult(Outcome.SUCCEEDED, len(result.instruments), kinds)
