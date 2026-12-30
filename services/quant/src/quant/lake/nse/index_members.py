"""Build clean/index_members/market=IN/nifty50.parquet: who was in the Nifty 50, from when to when.

Each ticker in nse/index_changes.toml is linked to its instrument on the day of the change, so a
membership survives renames. Before writing, today's members must equal the list NSE publishes:
a member NSE no longer lists means a change is missing from the file, and fails. Around a known
change NSE's list may show either side of it. Extra names are a warning: a company split off
from a member is listed for a few days with no replacement.
"""

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

import pyarrow as pa

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField, Outcome
from quant.errors import AppError
from quant.lake.guards import SizeStatus, assess_size
from quant.lake.nse.constants import (
    INDEX_LIST_GRACE_DAYS,
    INDEX_LIST_URL,
    MEMBERS_DATASET,
    MEMBERS_JOB,
    MEMBERS_KEY,
)
from quant.lake.nse.identity import HistoryRow, Tickers
from quant.lake.nse.index_changes import IndexList, load_index_changes, members_error
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.nse.symbol_changes import UNREACHABLE
from quant.lake.runs import RunRecord, record_run
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage
from quant.lake.tables import read_rows, schema_of, to_parquet
from quant.logs import get_logger

Fetch = Callable[[str], bytes]
SYMBOL_COLUMN = "Symbol"
MEMBER_SCHEMA = schema_of(instrument_id=pa.string(), symbol=pa.string(), valid_from=pa.date32(), valid_to=pa.date32())


@dataclass(frozen=True)
class Membership:
    instrument_id: str
    symbol: str  # its ticker when it joined
    valid_from: date
    valid_to: date | None = None  # its last day in the index; None = still a member


class _Members:
    """The index as it changes: who is in now, and every membership that has ended."""

    def __init__(self, history: list[HistoryRow]) -> None:
        self._tickers = Tickers(history)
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


def build_memberships(index: IndexList, history: list[HistoryRow]) -> list[Membership]:
    """Every membership in order of joining; any entry that does not fit is refused by name."""
    members = _Members(history)
    for symbol in index.members:
        members.join(symbol, index.start)
    for change in index.changes:
        for symbol in change.out:
            members.leave(symbol, change.day)
        for symbol in change.into:
            members.join(symbol, change.day)
        if len(members.current) != change.size:
            raise members_error(f"{change.day}: leaves {len(members.current)} members, not {change.size}")
    return sorted([*members.ended, *members.current.values()], key=lambda m: (m.valid_from, m.symbol))


def members_on(memberships: list[Membership], day: date) -> set[str]:
    return {m.instrument_id for m in memberships if m.valid_from <= day and (m.valid_to is None or day <= m.valid_to)}


def _published(fetch: Fetch) -> list[str] | None:
    """The tickers NSE lists today; None (a warning) when its site cannot be reached."""
    try:
        data = fetch(INDEX_LIST_URL)
    except AppError as err:
        if err.code not in UNREACHABLE:
            raise
        get_logger().warning(
            LogEvent.NSE_MEMBERS_UNCHECKED,
            msg=f"NSE's Nifty 50 list cannot be reached, so today's members were not checked: {err.detail}",
            **{LogField.CODE: err.code.value},
        )
        return None
    return parse_index_list(data)


def parse_index_list(data: bytes) -> list[str]:
    """The tickers in NSE's published member list."""
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
    if SYMBOL_COLUMN not in (rows.fieldnames or []):
        raise AppError(ErrorCode.NSE_FORMAT_UNKNOWN, f"NSE's Nifty 50 list has unexpected columns {rows.fieldnames}")
    return [row[SYMBOL_COLUMN].strip() for row in rows]


def _check(memberships: list[Membership], history: list[HistoryRow], listed: list[str], latest: date) -> None:
    tickers = Tickers(history)
    by_id = {tickers.on(symbol, latest) or symbol: symbol for symbol in listed}
    grace = timedelta(days=INDEX_LIST_GRACE_DAYS)
    sides = [members_on(memberships, day) for day in (latest, latest - grace, latest + grace)]
    if not any(side <= set(by_id) for side in sides):
        names = {m.instrument_id: m.symbol for m in memberships}
        gone = sorted(names[i] for i in sides[0] - set(by_id))
        new = sorted(by_id[i] for i in set(by_id) - sides[0])
        raise members_error(
            f"on {latest} NSE no longer lists {', '.join(gone)} and lists {', '.join(new) or 'nobody'} instead; "
            "add the change"
        )
    if extra := sorted(by_id[i] for i in set(by_id) - set().union(*sides)):
        get_logger().warning(
            LogEvent.NSE_MEMBERS_EXTRA,
            msg=f"NSE also lists {', '.join(extra)} in the Nifty 50; usually a company just split off from a member",
            **{LogField.DAY: latest.isoformat()},
        )


def update_members(
    store: R2Storage,
    fetch: Fetch,
    latest: date,
    *,
    run_id: str,
    now: datetime,
    index: IndexList | None = None,
    measure: Callable[[], int] | None = None,
) -> None:
    """Rebuild the member table; any failure raises and leaves the stored table as it was."""
    if assess_size((measure or store.total_size)()) is SizeStatus.STOP:
        raise AppError(ErrorCode.LAKE_STORAGE_FULL)
    history = [HistoryRow(**row) for row in read_rows(store, HISTORY_KEY)]
    memberships = build_memberships(index or load_index_changes(), history)
    listed = _published(fetch)
    if listed is not None:
        _check(memberships, history, listed, latest)
    snapshot(store, MEMBERS_KEY, run_id)
    store.put_bytes(MEMBERS_KEY, to_parquet(memberships, MEMBER_SCHEMA))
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
            rows_in=len(listed or []),
            rows_out=len(memberships),
            checks_failed=0,
            outcome=Outcome.SUCCEEDED.value,
        ),
    )
