"""Build clean/index_members/market=IN/nifty50.parquet: who was in the Nifty 50, from when to when.

Each ticker in nse/index_changes.toml is linked to its instrument on the day of the change, so a
membership survives renames. The table holds what is true up to the newest session in the
instruments table: a change announced for a later day waits, so an empty `valid_to` always means
"a member on the newest session". Today's members are checked against NSE's list first
(nse/index_list.py). The file records how far it reaches and when it was last checked.
"""

import io
import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta

import pyarrow as pa
import pyarrow.parquet as pq

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.nse.constants import INDEX_LIST_GRACE_DAYS, MEMBERS_DATASET, MEMBERS_JOB, MEMBERS_KEY
from quant.lake.nse.identity import HistoryRow, Tickers
from quant.lake.nse.index_changes import IndexList, load_index_changes, members_error
from quant.lake.nse.index_list import Fetch, compare, published, track_extra
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.runs import RunRecord, record_run
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.lake.tables import read_rows, schema_of, to_parquet
from quant.logs import get_logger

STATE = b"members_state"  # schema metadata of the member table
MEMBER_SCHEMA = schema_of(instrument_id=pa.string(), symbol=pa.string(), valid_from=pa.date32(), valid_to=pa.date32())


@dataclass(frozen=True)
class Membership:
    instrument_id: str
    symbol: str  # its ticker when it joined
    valid_from: date
    valid_to: date | None = None  # its last day in the index; None = a member on the newest session


@dataclass(frozen=True)
class MembersState:
    through: date  # the newest session the table covers
    checked: date  # the last session whose members were compared with NSE's list
    extra: dict[str, date] = field(default_factory=dict)  # tickers only NSE lists, and since when


class _Members:
    """The index as it changes: who is in now, and every membership that has ended."""

    def __init__(self, tickers: Tickers) -> None:
        self._tickers = tickers
        self.current: dict[str, Membership] = {}
        self.ended: list[Membership] = []

    def _linked(self, symbol: str, day: date) -> str:
        instrument = self._tickers.on(symbol, day)
        if instrument is None:
            raise members_error(f"{day}: no single instrument traded as {symbol}")
        return instrument

    def join(self, symbol: str, day: date) -> None:
        instrument = self._linked(symbol, day)
        if instrument in self.current:
            raise members_error(f"{day}: {symbol} is already a member")
        self.current[instrument] = Membership(instrument, symbol, day)

    def leave(self, symbol: str, day: date) -> None:
        leaving = self.current.pop(self._linked(symbol, day), None)
        if leaving is None:
            raise members_error(f"{day}: {symbol} is not a member")
        self.ended.append(replace(leaving, valid_to=day - timedelta(days=1)))


def build_memberships(index: IndexList, tickers: Tickers, through: date) -> list[Membership]:
    """Every membership known by `through`, in order of joining; an entry that does not fit is refused by name."""
    members = _Members(tickers)
    for symbol in index.members:
        members.join(symbol, index.start)
    for change in index.changes:
        if change.day > through:
            break  # announced, not in force yet
        for symbol in change.out:
            members.leave(symbol, change.day)
        for symbol in change.into:
            members.join(symbol, change.day)
        if len(members.current) != change.size:
            raise members_error(f"{change.day}: leaves {len(members.current)} members, not {change.size}")
    return sorted([*members.ended, *members.current.values()], key=lambda m: (m.valid_from, m.symbol))


def members_on(memberships: list[Membership], day: date) -> dict[str, str]:
    """Instrument to joining ticker, for every member on `day`."""
    return {
        m.instrument_id: m.symbol
        for m in memberships
        if m.valid_from <= day and (m.valid_to is None or day <= m.valid_to)
    }


def members_state(store: R2Storage) -> MembersState | None:
    """What the stored table covers; None when there is none."""
    try:
        data = store.get_bytes(MEMBERS_KEY)
    except AppError as err:
        if err.code is not ErrorCode.LAKE_NOT_FOUND:
            raise
        return None
    raw = json.loads((pq.read_schema(io.BytesIO(data)).metadata or {})[STATE])
    extra = {symbol: date.fromisoformat(first) for symbol, first in raw["extra"].items()}
    return MembersState(date.fromisoformat(raw["through"]), date.fromisoformat(raw["checked"]), extra)


def update_members(
    store: R2Storage,
    fetch: Fetch,
    *,
    run_id: str,
    now: datetime,
    index: IndexList | None = None,
    measure: Callable[[], int] | None = None,
) -> None:
    """Rebuild the member table; any failure raises and leaves the stored table as it was."""
    if assess_size((measure or store.total_size)()) is SizeStatus.STOP:
        raise AppError(ErrorCode.LAKE_STORAGE_FULL)
    index = index or load_index_changes()
    history = [HistoryRow(**row) for row in read_rows(store, HISTORY_KEY)]
    latest, tickers = max(row.valid_to for row in history), Tickers(history)
    memberships = build_memberships(index, tickers, latest)
    before = members_state(store)
    state = _checked(index, tickers, memberships, fetch, latest=latest, before=before)
    if before is not None:
        _log_changes([Membership(**row) for row in read_rows(store, MEMBERS_KEY)], memberships)
    snapshot(store, MEMBERS_KEY, run_id)
    metadata = json.dumps(state.__dict__, default=date.isoformat)
    store.put_bytes(MEMBERS_KEY, to_parquet(memberships, MEMBER_SCHEMA.with_metadata({STATE: metadata})))
    _finished(store, memberships, latest, run_id, now)


def _checked(
    index: IndexList,
    tickers: Tickers,
    memberships: list[Membership],
    fetch: Fetch,
    *,
    latest: date,
    before: MembersState | None,
) -> MembersState:
    """Compare today's members with NSE's list, and return what the table may now claim."""
    symbols = published(fetch, latest, before.checked if before else None)
    if symbols is None and before is not None:
        return replace(before, through=latest)
    listed = {tickers.on(symbol, latest) or symbol: symbol for symbol in symbols or []}
    week = timedelta(days=INDEX_LIST_GRACE_DAYS)
    ahead = build_memberships(index, tickers, latest + week)
    nearby = [set(members_on(memberships, latest - week)), set(members_on(ahead, latest + week))]
    extra = compare(listed, members_on(memberships, latest), nearby, latest)
    return MembersState(latest, latest, track_extra(extra, before.extra if before else {}, latest))


def _log_changes(old: list[Membership], new: list[Membership]) -> None:
    """Every row that differs from the stored table, so a wrong date or a rewritten past is seen."""
    removed, added = set(old) - set(new), set(new) - set(old)
    if removed or added:
        text = "; ".join(
            f"{sign} {m.symbol} {m.valid_from} to {m.valid_to or 'now'}"
            for sign, rows in (("-", removed), ("+", added))
            for m in sorted(rows, key=lambda m: (m.valid_from, m.symbol))
        )
        get_logger().warning(LogEvent.NSE_MEMBERS_CHANGED, msg=f"Nifty 50 memberships changed: {text}")


def _finished(store: R2Storage, memberships: list[Membership], latest: date, run_id: str, now: datetime) -> None:
    get_logger().info(
        LogEvent.NSE_MEMBERS_SUCCEEDED,
        msg=f"{len(memberships)} Nifty 50 memberships; {len(members_on(memberships, latest))} members on {latest}",
        **{LogField.ROWS: len(memberships), LogField.OUTCOME: Outcome.SUCCEEDED.value},
    )
    record_run(
        store,
        RunRecord(
            run_id=run_id,
            job=MEMBERS_JOB,
            dataset=MEMBERS_DATASET,
            started_at=now,
            finished_at=datetime.now(UTC),
            rows_in=len(memberships),
            rows_out=len(memberships),
            checks_failed=0,
            outcome=Outcome.SUCCEEDED.value,
        ),
    )
