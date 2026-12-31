"""Build clean/corporate_actions/market=IN/ from the PR files in raw/.

The notices (nse/notice_table.py) are linked to instruments and merged (nse/actions.py) into
actions.parquet, one row per instrument, ex-date and kind, and reviews.parquet, what the rules
would not decide. The actions file records the newest session it covers with no gap before it,
which the update's gate checks, so a failed or incomplete run is tried again.
"""

import io
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import cache

import pyarrow as pa
import pyarrow.parquet as pq

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.calendars import sessions_between
from quant.lake.constants import Market
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.nse.action_fixes import apply_fixes, load_action_fixes
from quant.lake.nse.actions import ActionResult, build_actions
from quant.lake.nse.constants import ACTION_REVIEWS_KEY, ACTIONS_DATASET, ACTIONS_JOB, ACTIONS_KEY
from quant.lake.nse.face_values import price_rights, read_face_values
from quant.lake.nse.identity import HistoryRow, Tickers
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.nse.notice_table import Calendar, PrDays, load_notices, pr_days
from quant.lake.nse.urls import pr_file
from quant.lake.runs import RunRecord, record_run
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.lake.tables import read_rows, schema_of, to_parquet
from quant.logs import get_logger

THROUGH = b"through"  # schema metadata of the actions file: the newest session it covers

_TEXT, _DAY, _NUMBER, _COUNT = pa.string(), pa.date32(), pa.float64(), pa.int32()
ACTION_SCHEMA = schema_of(
    instrument_id=_TEXT, symbol=_TEXT, ex_date=_DAY, kind=_TEXT, cash=_NUMBER, new=_COUNT, held=_COUNT,
    face_before=_NUMBER, face_after=_NUMBER, premium=_NUMBER, issue_price=_NUMBER,
    purpose=_TEXT, possibly_cut=pa.bool_(), source=_TEXT,
)  # fmt: skip
REVIEW_SCHEMA = schema_of(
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
    return through_of(data)


def through_of(data: bytes) -> date | None:
    """The newest session an actions file says it covers."""
    metadata = pq.read_schema(io.BytesIO(data)).metadata or {}
    return date.fromisoformat(metadata[THROUGH].decode()) if THROUGH in metadata else None


def india_sessions(first: date, last: date) -> list[date]:
    return sessions_between(Market.INDIA, first, last)


def update_actions(
    store: R2Storage,
    years: Iterable[int],
    *,
    run_id: str,
    now: datetime,
    calendar: Calendar = india_sessions,
    measure: Callable[[], int] | None = None,
) -> ActionTableResult:
    """Read the notices of `years` (and of any year with new PR files), then rebuild both tables."""
    if assess_size((measure or store.total_size)()) is SizeStatus.STOP:
        raise AppError(ErrorCode.LAKE_STORAGE_FULL)
    days = pr_days(store, calendar)
    if days is None:
        get_logger().warning(LogEvent.NSE_ACTIONS_NO_FILES, msg="No PR file is in raw/ yet: no corporate actions built")
        return ActionTableResult(0, {})
    notices = load_notices(store, days, set(years))
    history = [HistoryRow(**row) for row in read_rows(store, HISTORY_KEY)]
    result = build_actions(notices, history)
    tickers = Tickers(history)
    apply_fixes(result, load_action_fixes(), tickers)
    _price_rights(store, result, days, tickers)
    _write(store, result, days.through, run_id)
    return _finished(store, result, len(notices), days.through, run_id=run_id, now=now)


def _price_rights(store: R2Storage, result: ActionResult, days: PrDays, tickers: Tickers) -> None:
    @cache
    def listed(day: date) -> dict[str, float]:
        return read_face_values(store.get_bytes(pr_file(day).raw_key), day) if day in days.stored else {}

    newest = {tickers.on(symbol, days.through): face for symbol, face in listed(days.through).items()}
    price_rights(
        result,
        now=lambda action: newest.get(action.instrument_id),
        then=lambda action: listed(action.ex_date).get(action.symbol),
    )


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
