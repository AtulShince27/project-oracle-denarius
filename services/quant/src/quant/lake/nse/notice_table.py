"""What NSE listed, year by year: clean/corporate_actions/market=IN/notices/year=YYYY.parquet.

Read from the PR files in raw/. A year is read when it is asked for, and also when raw/ holds
more of its files than last time or the rules for reading them have changed: the first run fills
in every year from 2010, a run cut short carries on where it stopped, and a file that arrives
late is picked up by any later run.

A session whose PR file is missing is a gap, never filled from an older file, whose terms may
have changed. `PrDays.through` stops before the first gap, so the update keeps trying.
"""

import io
from bisect import bisect_right
from collections.abc import Callable, Collection
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import pairwise

import pyarrow as pa
import pyarrow.parquet as pq

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.nse.constants import (
    NEXT_SESSION_SEARCH_DAYS,
    NOTICE_RULES_VERSION,
    NOTICES_KEY_TEMPLATE,
    NOTICES_PREFIX,
    PR_RAW_PREFIX,
)
from quant.lake.nse.notices import Notice, dropped, due, read_notices
from quant.lake.nse.urls import pr_day, pr_file
from quant.lake.storage import R2Storage
from quant.lake.tables import read_rows, schema_of, to_parquet
from quant.logs import get_logger

Calendar = Callable[[date, date], list[date]]

FILES = b"pr_files"  # schema metadata of a year's notices: how many PR files they were read from
RULES = b"rules"  # and the version of the rules that read them
_TEXT, _DAY = pa.string(), pa.date32()
NOTICE_SCHEMA = schema_of(
    symbol=_TEXT, series=_TEXT, ex_date=_DAY, record_date=_DAY, file_day=_DAY, purpose=_TEXT, stood=pa.bool_()
)


@dataclass(frozen=True)
class PrDays:
    stored: list[date]  # sessions with a PR file in raw/
    sessions: list[date]  # every session from the first stored one until just after the last

    @property
    def missing(self) -> list[date]:
        have = set(self.stored)
        return [day for day in self.sessions if day <= self.stored[-1] and day not in have]

    @property
    def through(self) -> date:
        """The newest session with no gap before it."""
        gaps = self.missing
        return self.stored[bisect_right(self.stored, gaps[0]) - 1] if gaps else self.stored[-1]


def pr_days(store: R2Storage, calendar: Calendar) -> PrDays | None:
    """The PR files in raw/ against the exchange calendar; None when there are none."""
    stored = sorted(pr_day(key) for key, _ in store.list_objects(PR_RAW_PREFIX))
    if not stored:
        return None
    end = stored[-1] + timedelta(days=NEXT_SESSION_SEARCH_DAYS)
    days = PrDays(stored, sorted({*calendar(stored[0], end), *stored, end}))
    if gaps := days.missing:
        get_logger().error(
            LogEvent.NSE_ACTIONS_FILES_MISSING,
            msg=f"No PR file in raw/ for {', '.join(map(str, gaps))}: their corporate actions are left out",
            **{LogField.ROWS: len(gaps), LogField.CODE: ErrorCode.NSE_FILE_MISSING.value},
        )
    return days


def load_notices(store: R2Storage, days: PrDays, asked: Collection[int]) -> list[Notice]:
    """Every year's notices, reading again the years `asked` for and those with new PR files."""
    known = {key for key, _ in store.list_objects(NOTICES_PREFIX)}
    notices: list[Notice] = []
    for year in sorted({day.year for day in days.stored}):
        key = NOTICES_KEY_TEMPLATE.format(year=year)
        files = sum(day.year == year for day in days.stored)
        if year not in asked and key in known and _marks_of(store, key) == _marks(files):
            notices += [Notice(**row) for row in read_rows(store, key)]
            continue
        found = _read_year(store, days, year)
        store.put_bytes(key, to_parquet(found, NOTICE_SCHEMA.with_metadata(_marks(files))))
        get_logger().info(
            LogEvent.NSE_ACTIONS_YEAR_READ,
            msg=f"{year}: {len(found)} share notices from {files} PR files",
            **{LogField.ROWS: len(found)},
        )
        notices += found
    return notices


def _marks(files: int) -> dict[bytes, bytes]:
    return {FILES: str(files).encode(), RULES: str(NOTICE_RULES_VERSION).encode()}


def _marks_of(store: R2Storage, key: str) -> dict[bytes, bytes]:
    metadata = pq.read_schema(io.BytesIO(store.get_bytes(key))).metadata or {}
    return {mark: metadata[mark] for mark in (FILES, RULES) if mark in metadata}


def _read_year(store: R2Storage, days: PrDays, year: int) -> list[Notice]:
    """What NSE listed for each session of `year`; an undated notice, repeated daily, is kept once."""
    following, preceding = dict(pairwise(days.sessions)), {b: a for a, b in pairwise(days.sessions)}
    dated: list[Notice] = []
    undated: dict[tuple[str, str, date | None, str], Notice] = {}
    listed: set[tuple[str, date | None]] = set()  # to notice an action first listed after its ex-date
    before = [day for day in days.stored if day.year < year][-1:]
    last: tuple[date, list[Notice]] | None = None
    for position, day in enumerate(before + [day for day in days.stored if day.year == year]):
        notices = _in_force(store, days, day)
        if day.year == year:
            for item in due(notices, day, following[day]):
                if item.ex_date is None:
                    key = (item.symbol, item.series, item.record_date, item.purpose)
                    stood = item.record_date is not None and following[day] >= item.record_date
                    undated[key] = replace(undated.get(key, item), stood=stood)
                else:
                    dated.append(item)
            if last and last[0] == preceding.get(day):
                dated += dropped(notices, last[1], day, following[day])
        last = (day, notices)
        if position:
            dated += [n for n in notices if n.ex_date and n.ex_date < day and (n.symbol, n.ex_date) not in listed]
        listed |= {(item.symbol, item.ex_date) for item in notices}
    return dated + list(undated.values())


def _in_force(store: R2Storage, days: PrDays, day: date) -> list[Notice]:
    """The notices in force on `day`: its own file, or the session's before it when NSE's file is empty."""
    preceding = {later: earlier for earlier, later in pairwise(days.sessions)}
    source: date | None = day
    while source in days.stored:
        notices = read_notices(store.get_bytes(pr_file(source).raw_key), source)
        if notices is not None:
            return notices
        get_logger().warning(
            LogEvent.NSE_ACTIONS_EMPTY_FILE,
            msg=f"{source}: NSE's corporate-actions file is empty; using the session before it",
            **{LogField.DAY: source.isoformat()},
        )
        source = preceding.get(source)
    raise AppError(ErrorCode.NSE_FORMAT_UNKNOWN, f"PR file of {day}: empty, and no file for the session before it")
