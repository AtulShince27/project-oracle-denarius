"""Check the calendar's holidays against NSE: a holiday with a daily file was a trading day.

The backfill fetches only the calendar's sessions, so a trading day the calendar wrongly
marks as a holiday (NSE moved Muharram 2013 at two days' notice) is skipped with no error.
This asks NSE for the file of every holiday and weekend day in a range: NSE also trades on
some Saturdays and Sundays (budget days, disaster-recovery tests), which the library misses. A 404 confirms the holiday;
a file means a missed trading day, to add to SESSIONS_ADDED. Known Muhurat sessions
(MUHURAT_SESSIONS) have a file but are left out of the lake on purpose, so they are not
asked about. Writes nothing; needs no lake key.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.calendars import sessions_between
from quant.lake.constants import MUHURAT_SESSIONS, Market
from quant.lake.nse.urls import bhavcopy_file
from quant.logs import get_logger

Fetch = Callable[[str], bytes]
ONE_DAY = timedelta(days=1)


@dataclass
class HolidayCheck:
    checked: int = 0
    left_out: int = 0  # known Muhurat sessions, not asked about
    trading_days: list[date] = field(default_factory=list)  # holidays NSE has a file for
    unchecked: list[tuple[date, ErrorCode]] = field(default_factory=list)  # NSE gave no clear answer


def calendar_holidays(market: Market, first: date, last: date) -> list[date]:
    """Days from `first` to `last`, weekends included, that the (corrected) calendar has no session for."""
    sessions = set(sessions_between(market, first, last))
    days = (first + ONE_DAY * offset for offset in range((last - first).days + 1))
    skip = sessions | MUHURAT_SESSIONS[market]
    return [day for day in days if day not in skip]


def check_known_holidays(market: Market, first: date, last: date, fetch: Fetch) -> HolidayCheck:
    """Check every calendar holiday from `first` to `last`, leaving out known Muhurat sessions."""
    left_out = sum(1 for day in MUHURAT_SESSIONS[market] if first <= day <= last)
    return check_holidays(calendar_holidays(market, first, last), fetch, left_out=left_out)


def check_holidays(days: Iterable[date], fetch: Fetch, *, left_out: int = 0) -> HolidayCheck:
    """Ask NSE about every day, even after a problem, so one run shows the whole picture."""
    result = HolidayCheck(left_out=left_out)
    for day in days:
        result.checked += 1
        url = bhavcopy_file(day).url
        try:
            fetch(url)
        except AppError as err:
            if err.code is not ErrorCode.NSE_FILE_MISSING:
                result.unchecked.append((day, err.code))
                get_logger().warning(
                    LogEvent.NSE_HOLIDAYS_UNCHECKED,
                    msg=f"{day}: no clear answer from NSE ({err.detail})",
                    **{LogField.DAY: day.isoformat(), LogField.CODE: err.code.value, LogField.URL: url},
                )
            continue
        result.trading_days.append(day)
        get_logger().error(
            LogEvent.NSE_HOLIDAYS_TRADING_DAY_FOUND,
            msg=f"{day}: the calendar says holiday but NSE has a daily file; add it to SESSIONS_ADDED",
            **{LogField.DAY: day.isoformat(), LogField.URL: url},
        )
    _summarise(result)
    return result


def _summarise(result: HolidayCheck) -> None:
    found = ", ".join(map(str, result.trading_days)) or "none has an NSE file"
    unchecked = f"; {len(result.unchecked)} unchecked" if result.unchecked else ""
    plural = "" if result.left_out == 1 else "s"
    muhurat = f"; {result.left_out} Muhurat session{plural} left out" if result.left_out else ""
    clean = not (result.trading_days or result.unchecked)
    log = get_logger().info if clean else get_logger().error
    log(
        LogEvent.NSE_HOLIDAYS_CHECKED,
        msg=f"{result.checked} calendar holidays checked: {found}{unchecked}{muhurat}",
        **{LogField.ROWS: result.checked},
    )
