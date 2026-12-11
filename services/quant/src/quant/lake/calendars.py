"""Trading sessions per market, from exchange_calendars (NSE via XBOM, NYSE via XNYS).

The library records Indian holidays only a year or so ahead. Past its coverage we
fall back to weekdays minus INDIA_EXTRA_HOLIDAYS and log that the holidays are
unconfirmed, so a missing NSE circular shows up in the logs instead of silently.
"""

from datetime import UTC, date, datetime, timedelta
from functools import cache

import exchange_calendars as xc
import pandas as pd

from quant.constants.log_events import LogEvent, LogField
from quant.lake.constants import (
    CALENDAR_CODE,
    CALENDAR_START,
    INDIA_EXTRA_HOLIDAYS,
    NO_DATA_MISSED_SESSIONS,
    Market,
)
from quant.logs import get_logger

WEEKEND_START = 5  # Saturday, as date.weekday()


@cache
def _calendar(market: Market) -> xc.ExchangeCalendar:
    return xc.get_calendar(CALENDAR_CODE[market], start=CALENDAR_START)


def _covered(market: Market, now: datetime) -> bool:
    return bool(pd.Timestamp(now).tz_convert(UTC) <= _calendar(market).last_session.tz_localize(UTC))


def _fallback_last_session(market: Market, now: datetime) -> date:
    get_logger().warning(
        LogEvent.CALENDAR_HOLIDAYS_UNCONFIRMED,
        msg=f"{market} holidays are not recorded for {now.date()}; counting weekdays only",
        **{LogField.SOURCE: CALENDAR_CODE[market]},
    )
    day = now.date() - timedelta(days=1)
    while day.weekday() >= WEEKEND_START or day in INDIA_EXTRA_HOLIDAYS:
        day -= timedelta(days=1)
    return day


def last_completed_session(market: Market, now: datetime) -> date:
    """The latest session whose close has passed at `now`."""
    if not _covered(market, now):
        return _fallback_last_session(market, now)
    stamp = _calendar(market).minute_to_past_session(pd.Timestamp(now).floor("min"))
    return stamp.date()  # type: ignore[no-any-return]


def missed_sessions(market: Market, latest_in_lake: date | None, now: datetime) -> int:
    """Completed sessions after the newest one the lake holds."""
    if latest_in_lake is None:
        return NO_DATA_MISSED_SESSIONS
    last = last_completed_session(market, now)
    if latest_in_lake >= last:
        return 0
    if not _covered(market, now):
        weekdays = pd.bdate_range(latest_in_lake + timedelta(days=1), last)
        return sum(1 for d in weekdays if d.date() not in INDIA_EXTRA_HOLIDAYS)
    return len(_calendar(market).sessions_in_range(latest_in_lake + timedelta(days=1), last))
