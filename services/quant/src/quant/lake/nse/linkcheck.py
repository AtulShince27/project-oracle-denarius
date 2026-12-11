"""Try the instrument linker on real NSE files for a range of days, writing nothing.

Downloads each day's bhavcopy and NSE's symbol-change list, links listings into
instruments, and reports how many there are and what needs review. A day that
cannot be read is reported and skipped; the run then exits as failed.
"""

from collections.abc import Callable, Iterable
from datetime import date

import pyarrow as pa

from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.constants import EXIT_FAILED, EXIT_OK
from quant.lake.nse.constants import REVIEW_LOG_LIMIT, SYMBOL_CHANGES_URL
from quant.lake.nse.instruments import LinkResult, link, listings_from_prices
from quant.lake.nse.parse import parse_bhavcopy
from quant.lake.nse.renames import parse_symbol_changes
from quant.lake.nse.urls import bhavcopy_file
from quant.logs import get_logger

Fetch = Callable[[str], bytes]


def _read_days(days: Iterable[date], fetch: Fetch) -> tuple[list[pa.Table], bool]:
    tables: list[pa.Table] = []
    all_read = True
    for day in days:
        file = bhavcopy_file(day)
        try:
            tables.append(parse_bhavcopy(file, fetch(file.url)))
        except AppError as err:
            all_read = False
            get_logger().error(
                LogEvent.NSE_LINK_DAY_FAILED,
                msg=f"{day}: {err.detail}",
                **{LogField.DAY: day.isoformat(), LogField.CODE: err.code.value},
            )
    return tables, all_read


def _report(result: LinkResult, days_read: int, listings: int) -> None:
    log = get_logger()
    for review in result.reviews[:REVIEW_LOG_LIMIT]:
        log.warning(LogEvent.NSE_LINK_REVIEW_NEEDED, msg=f"{review.kind}: {review.detail}", kind=review.kind.value)
    hidden = len(result.reviews) - REVIEW_LOG_LIMIT
    more = f" (first {REVIEW_LOG_LIMIT} shown, and {hidden} more)" if hidden > 0 else ""
    log.info(
        LogEvent.NSE_LINK_SUCCEEDED,
        msg=(
            f"{days_read} days, {listings} listings, {len(result.instruments)} instruments, "
            f"{len(result.reviews)} to review{more}"
        ),
        **{LogField.ROWS: len(result.history)},
    )


def link_check(days: list[date], fetch: Fetch) -> int:
    try:
        renames = parse_symbol_changes(fetch(SYMBOL_CHANGES_URL))
    except AppError as err:
        get_logger().error(LogEvent.NSE_LINK_DAY_FAILED, msg=err.detail, **{LogField.CODE: err.code.value})
        return EXIT_FAILED
    tables, all_read = _read_days(days, fetch)
    if not tables:
        return EXIT_FAILED
    listings, sessions = listings_from_prices(tables)
    _report(link(listings, sessions, renames), len(tables), len(listings))
    return EXIT_OK if all_read else EXIT_FAILED
