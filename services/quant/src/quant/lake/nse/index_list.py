"""Compare our Nifty 50 members with the list NSE publishes.

A member NSE no longer lists means a change is missing from nse/index_changes.toml, and fails.
Within a week of a known change NSE's list may show either side of it, with a warning, because
the date may be wrong. Extra names are a warning too: a company split off from a member is
listed for a few days or weeks with no replacement. One that stays longer is a real addition,
and fails.
"""

import csv
import io
from collections.abc import Callable
from datetime import date

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.nse.constants import INDEX_EXTRA_MAX_DAYS, INDEX_LIST_URL, INDEX_UNCHECKED_MAX_DAYS
from quant.lake.nse.index_changes import members_error
from quant.lake.nse.symbol_changes import UNREACHABLE
from quant.logs import get_logger

Fetch = Callable[[str], bytes]
SYMBOL_COLUMN = "Symbol"


def parse_index_list(data: bytes) -> list[str]:
    """The tickers in NSE's published member list."""
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
    if SYMBOL_COLUMN not in (rows.fieldnames or []):
        raise AppError(ErrorCode.NSE_FORMAT_UNKNOWN, f"NSE's Nifty 50 list has unexpected columns {rows.fieldnames}")
    return [row[SYMBOL_COLUMN].strip() for row in rows]


def published(fetch: Fetch, latest: date, last_checked: date | None) -> list[str] | None:
    """The tickers NSE lists today; None (a warning) when unreachable and the last check is recent."""
    try:
        return parse_index_list(fetch(INDEX_LIST_URL))
    except AppError as err:
        recent = last_checked is not None and (latest - last_checked).days <= INDEX_UNCHECKED_MAX_DAYS
        if err.code not in UNREACHABLE or not recent:
            raise
        get_logger().warning(
            LogEvent.NSE_MEMBERS_UNCHECKED,
            msg=f"NSE's Nifty 50 list cannot be reached; members last checked on {last_checked}: {err.detail}",
            **{LogField.CODE: err.code.value},
        )
        return None


def compare(listed: dict[str, str], now: dict[str, str], nearby: list[set[str]], latest: date) -> list[str]:
    """The extra tickers NSE lists; raises when it no longer lists one of ours.

    `listed` and `now` map instrument to ticker: NSE's list, and our members on `latest`.
    `nearby` holds our members a week before and a week after.
    """
    if not set(now) <= set(listed):
        if not any(side <= set(listed) for side in nearby):
            gone = ", ".join(sorted(now[i] for i in set(now) - set(listed)))
            new = ", ".join(sorted(listed[i] for i in set(listed) - set(now)))
            raise members_error(f"on {latest} NSE no longer lists {gone} and lists {new or 'nobody'} instead")
        get_logger().warning(
            LogEvent.NSE_MEMBERS_DATE_DIFFERS,
            msg=f"On {latest} NSE's list still shows the other side of a change this week; check the change's date",
            **{LogField.DAY: latest.isoformat()},
        )
        return []
    extra = set(listed) - set(now)
    return [] if any(set(listed) == side for side in nearby) else sorted(listed[i] for i in extra)


def track_extra(extra: list[str], since: dict[str, date], latest: date) -> dict[str, date]:
    """When each extra ticker was first seen; raises for one that has stayed too long to be a split-off."""
    tracked = {symbol: since.get(symbol, latest) for symbol in extra}
    stayed = [symbol for symbol, first in tracked.items() if (latest - first).days > INDEX_EXTRA_MAX_DAYS]
    if stayed:
        raise members_error(f"NSE has listed {', '.join(stayed)} for over {INDEX_EXTRA_MAX_DAYS} days")
    if tracked:
        get_logger().warning(
            LogEvent.NSE_MEMBERS_EXTRA,
            msg=f"NSE also lists {', '.join(extra)} in the Nifty 50; usually a company just split off from a member",
            **{LogField.DAY: latest.isoformat()},
        )
    return tracked
