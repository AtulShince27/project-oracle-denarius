"""Trading sessions per market, from exchange_calendars (NSE via XBOM, NYSE via XNYS).

The library records holidays only so far ahead (Indian ones currently to 2026), and
misses holidays the exchange moved at short notice: SESSIONS_ADDED and SESSIONS_REMOVED
correct those inside its coverage.
Within its coverage we use its sessions; past it we count weekdays minus
EXTRA_HOLIDAYS, judge "today" by the exchange's own close time, and warn about any year
with no holidays recorded there, so a missing NSE circular shows up instead of hiding.
Naive datetimes are treated as UTC.
"""

from datetime import UTC, date, datetime, timedelta
from functools import cache
from zoneinfo import ZoneInfo

import exchange_calendars as xc
import pandas as pd

from quant.constants.log_events import LogEvent, LogField
from quant.lake.constants import (
    CALENDAR_CODE,
    CALENDAR_START,
    EXTRA_HOLIDAYS,
    MUHURAT_SESSIONS,
    NO_DATA_MISSED_SESSIONS,
    SESSION_CLOSE,
    SESSIONS_ADDED,
    SESSIONS_REMOVED,
    Market,
)
from quant.logs import get_logger

WEEKEND_START = 5  # Saturday, as date.weekday()
ONE_DAY = timedelta(days=1)


@cache
def _calendar_built_on(market: Market, built_on: date) -> xc.ExchangeCalendar:
    # Keyed by the build date: the library sets the calendar's end relative to
    # today, so a long-running process rebuilds it once a day.
    return xc.get_calendar(CALENDAR_CODE[market], start=CALENDAR_START)


def _calendar(market: Market) -> xc.ExchangeCalendar:
    return _calendar_built_on(market, datetime.now(UTC).date())


def _as_utc(now: datetime) -> datetime:
    return now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)


def _local(market: Market, now: datetime) -> datetime:
    return now.astimezone(ZoneInfo(SESSION_CLOSE[market][0]))


def _coverage_end(market: Market) -> date:
    end: date = _calendar(market).last_session.date()
    return end


def _is_open_day(market: Market, day: date) -> bool:
    return day.weekday() < WEEKEND_START and day not in EXTRA_HOLIDAYS[market]


def _warn_if_unrecorded(market: Market, first_year: int, last_year: int) -> None:
    """Past the library's coverage, warn about any year whose holidays are not in EXTRA_HOLIDAYS either."""
    recorded = {day.year for day in EXTRA_HOLIDAYS[market]}
    unrecorded = [str(year) for year in range(first_year, last_year + 1) if year not in recorded]
    if unrecorded:
        get_logger().warning(
            LogEvent.CALENDAR_HOLIDAYS_UNCONFIRMED,
            msg=f"{market} holidays are not recorded for {', '.join(unrecorded)}; counting weekdays only",
            **{LogField.SOURCE: CALENDAR_CODE[market], LogField.MARKET: market.value},
        )


def _fallback_last_session(market: Market, now: datetime) -> date:
    local = _local(market, now)
    day = local.date()
    if not (_is_open_day(market, day) and local.time() >= SESSION_CLOSE[market][1]):
        day -= ONE_DAY
    while not _is_open_day(market, day):
        day -= ONE_DAY
    _warn_if_unrecorded(market, local.year, local.year)
    return day


def last_completed_session(market: Market, now: datetime) -> date:
    """The latest session whose close has passed at `now`."""
    now_utc = _as_utc(now)
    if _local(market, now_utc).date() > _coverage_end(market):
        return _fallback_last_session(market, now_utc)
    calendar = _calendar(market)
    minute = pd.Timestamp(now_utc).floor("min")
    if minute > calendar.last_minute:  # after the close of the last covered session
        last_session: date = calendar.last_session.date()
        return last_session
    stamp = calendar.minute_to_past_session(minute)
    session: date = stamp.date()
    return session


def _open_weekdays(market: Market, first: date, last: date) -> list[date]:
    days = (first + ONE_DAY * offset for offset in range((last - first).days + 1))
    return [day for day in days if _is_open_day(market, day)]


def _corrected(market: Market, first: date, last: date) -> list[date]:
    library = {stamp.date() for stamp in _calendar(market).sessions_in_range(first, last)}
    added = {day for day in SESSIONS_ADDED[market] if first <= day <= last}
    return sorted((library | added) - SESSIONS_REMOVED[market] - MUHURAT_SESSIONS[market])


def sessions_between(market: Market, first: date, last: date) -> list[date]:
    """Every session from `first` to `last`, both included; past the library's coverage, open weekdays."""
    first = max(first, _calendar(market).first_session.date())  # the lake starts at CALENDAR_START
    if first > last:
        return []
    covered_end = min(last, _coverage_end(market))
    covered: list[date] = []
    if first <= covered_end:
        covered = _corrected(market, first, covered_end)
    beyond_start = max(first, _coverage_end(market) + ONE_DAY)
    beyond = _open_weekdays(market, beyond_start, last) if beyond_start <= last else []
    if beyond:
        _warn_if_unrecorded(market, beyond_start.year, last.year)
    return covered + beyond


def missed_sessions(market: Market, latest_in_lake: date | None, now: datetime) -> int:
    """Completed sessions after the newest one the lake holds."""
    if latest_in_lake is None:
        return NO_DATA_MISSED_SESSIONS
    return len(sessions_between(market, latest_in_lake + ONE_DAY, last_completed_session(market, now)))
