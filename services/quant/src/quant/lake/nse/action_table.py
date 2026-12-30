"""Build clean/corporate_actions/market=IN/ from the PR files in raw/.

Two stages. notices/year=YYYY.parquet holds what NSE listed, read from each day's file: the
years asked for are read again, and any year from 2010 that has no notices yet is filled in, so
the first run needs no separate backfill (and a run cut short carries on from the last finished
year). Then all notices are linked and merged (nse/actions.py) into actions.parquet, one row per
instrument, ex-date and kind, and reviews.parquet, what the rules would not decide. The actions
file records the newest session it covers, which the update's gate checks.
"""

import io
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.calendars import sessions_between
from quant.lake.constants import Market
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.nse.actions import ActionResult, build_actions
from quant.lake.nse.constants import (
    ACTION_REVIEWS_KEY,
    ACTIONS_DATASET,
    ACTIONS_JOB,
    ACTIONS_KEY,
    NEXT_SESSION_SEARCH_DAYS,
    NOTICES_KEY_TEMPLATE,
    PR_RAW_PREFIX,
)
from quant.lake.nse.identity import HistoryRow
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.nse.notices import Notice, due, read_notices
from quant.lake.nse.urls import pr_day, pr_file
from quant.lake.runs import RunRecord, record_run
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.lake.tables import read_rows, to_parquet
from quant.logs import get_logger

THROUGH = b"through"  # schema metadata of the actions file: the newest session it covers

_TEXT, _DAY, _NUMBER, _COUNT = pa.string(), pa.date32(), pa.float64(), pa.int32()


def _schema(**columns: pa.DataType) -> pa.Schema:
    fields: list[pa.Field[Any]] = [pa.field(name, kind) for name, kind in columns.items()]
    return pa.schema(fields)


NOTICE_SCHEMA = _schema(symbol=_TEXT, series=_TEXT, ex_date=_DAY, record_date=_DAY, file_day=_DAY, purpose=_TEXT)
ACTION_SCHEMA = _schema(
    instrument_id=_TEXT, symbol=_TEXT, ex_date=_DAY, kind=_TEXT, cash=_NUMBER, new=_COUNT, held=_COUNT,
    face_before=_NUMBER, face_after=_NUMBER, premium=_NUMBER, purpose=_TEXT, possibly_cut=pa.bool_(), source=_TEXT,
)  # fmt: skip
REVIEW_SCHEMA = _schema(
    reason=_TEXT, symbol=_TEXT, instrument_id=_TEXT, ex_date=_DAY, record_date=_DAY, purpose=_TEXT, detail=_TEXT
)


@dataclass(frozen=True)
class ActionTableResult:
    actions: int
    reviews: dict[str, int]


def actions_through(store: R2Storage) -> date | None:
    """The newest session the stored actions cover; None when there is no table yet."""
    try:
        data = store.get_bytes(ACTIONS_KEY)
    except AppError as err:
        if err.code is not ErrorCode.LAKE_NOT_FOUND:
            raise
        return None
    metadata = pq.read_schema(io.BytesIO(data)).metadata or {}
    return date.fromisoformat(metadata[THROUGH].decode()) if THROUGH in metadata else None


def update_actions(
    store: R2Storage,
    years: Iterable[int],
    *,
    run_id: str,
    now: datetime,
    measure: Callable[[], int] | None = None,
) -> ActionTableResult:
    """Read the notices of `years` (and of years never read), then rebuild both tables."""
    if assess_size((measure or store.total_size)()) is SizeStatus.STOP:
        raise AppError(ErrorCode.LAKE_STORAGE_FULL)
    days = sorted(pr_day(key) for key, _ in store.list_objects(PR_RAW_PREFIX))
    if not days:
        get_logger().warning(LogEvent.NSE_ACTIONS_NO_FILES, msg="No PR file is in raw/ yet: no corporate actions built")
        return ActionTableResult(0, {})
    asked = set(years)
    stored = {key for key, _ in store.list_objects(NOTICES_KEY_TEMPLATE.partition("{")[0])}
    notices: list[Notice] = []
    for year in sorted({day.year for day in days}):
        key = NOTICES_KEY_TEMPLATE.format(year=year)
        if year in asked or key not in stored:
            found = _read_year(store, days, year)
            store.put_bytes(key, to_parquet(found, NOTICE_SCHEMA))
            notices += found
        else:
            notices += [Notice(**row) for row in read_rows(store, key)]
    result = build_actions(notices, [HistoryRow(**row) for row in read_rows(store, HISTORY_KEY)])
    _write(store, result, days[-1], run_id)
    return _finished(store, result, len(notices), days[-1], run_id=run_id, now=now)


def _read_year(store: R2Storage, days: list[date], year: int) -> list[Notice]:
    """What NSE listed for each session of `year`; an undated notice, repeated daily, is kept once."""
    dated: list[Notice] = []
    undated: dict[tuple[str, str, date | None, str], Notice] = {}
    in_year = [position for position, day in enumerate(days) if day.year == year]
    for position in in_year:
        day = days[position]
        following = days[position + 1] if position + 1 < len(days) else _next_session(day)
        for item in due(_listed(store, days, position), day, following):
            if item.ex_date is None:
                undated.setdefault((item.symbol, item.series, item.record_date, item.purpose), item)
            else:
                dated.append(item)
    get_logger().info(
        LogEvent.NSE_ACTIONS_YEAR_READ,
        msg=f"{year}: {len(dated)} notices with an ex-date and {len(undated)} without, from {len(in_year)} PR files",
        **{LogField.ROWS: len(dated) + len(undated)},
    )
    return dated + list(undated.values())


def _listed(store: R2Storage, days: list[date], position: int) -> list[Notice]:
    """The notices in force on a session: its own file, or the one before when NSE's file is empty."""
    for day in reversed(days[: position + 1]):
        notices = read_notices(store.get_bytes(pr_file(day).raw_key), day)
        if notices is not None:
            return notices
        get_logger().warning(
            LogEvent.NSE_ACTIONS_EMPTY_FILE,
            msg=f"{day}: NSE's corporate-actions file is empty; using the session before it",
            **{LogField.DAY: day.isoformat()},
        )
    raise AppError(ErrorCode.NSE_FORMAT_UNKNOWN, f"every PR file up to {days[position]} has an empty actions file")


def _next_session(day: date) -> date:
    end = day + timedelta(days=NEXT_SESSION_SEARCH_DAYS)
    return next(iter(sessions_between(Market.INDIA, day + timedelta(days=1), end)), end)


def _write(store: R2Storage, result: ActionResult, through: date, run_id: str) -> None:
    """Reviews first: the actions file carries the date the gate trusts, so it is replaced last."""
    for key in (ACTION_REVIEWS_KEY, ACTIONS_KEY):
        snapshot(store, key, run_id)
    store.put_bytes(ACTION_REVIEWS_KEY, to_parquet(result.reviews, REVIEW_SCHEMA))
    schema = ACTION_SCHEMA.with_metadata({THROUGH: through.isoformat()})
    store.put_bytes(ACTIONS_KEY, to_parquet(result.actions, schema))


def _finished(
    store: R2Storage, result: ActionResult, notices: int, through: date, *, run_id: str, now: datetime
) -> ActionTableResult:
    kinds = dict(sorted(Counter(action.kind.value for action in result.actions).items()))
    reasons = dict(sorted(Counter(review.reason.value for review in result.reviews).items()))
    get_logger().info(
        LogEvent.NSE_ACTIONS_SUCCEEDED,
        msg=(
            f"{len(result.actions)} corporate actions to {through} from {notices} notices {kinds or ''}; "
            f"{len(result.reviews)} to review {reasons or ''}"
        ),
        **{LogField.ROWS: len(result.actions), LogField.OUTCOME: Outcome.SUCCEEDED.value},
    )
    record_run(
        store,
        RunRecord(
            run_id=run_id,
            job=ACTIONS_JOB,
            dataset=ACTIONS_DATASET,
            started_at=now,
            finished_at=datetime.now(UTC),
            rows_in=notices,
            rows_out=len(result.actions),
            checks_failed=len(result.reviews),
            outcome=Outcome.SUCCEEDED.value,
        ),
    )
    return ActionTableResult(len(result.actions), reasons)
