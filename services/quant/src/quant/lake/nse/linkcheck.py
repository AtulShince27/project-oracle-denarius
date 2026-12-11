"""Try the instrument linker on real NSE files for a range of days, writing nothing.

Downloads each day's bhavcopy and NSE's symbol-change list, links listings into
instruments, and reports how many there are and what needs review. A day that
cannot be read is reported and skipped; the run then exits as failed.
"""

from collections import Counter
from collections.abc import Callable, Iterable
from datetime import date

import pyarrow as pa

from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.constants import EXIT_FAILED, EXIT_OK
from quant.lake.nse.constants import REVIEW_LOG_PER_KIND, SYMBOL_CHANGES_URL
from quant.lake.nse.instruments import LinkResult, link
from quant.lake.nse.listings import listings_from_prices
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


def _report(result: LinkResult, days_read: int, days_total: int, listings: int) -> None:
    log = get_logger()
    kinds = Counter(review.kind.value for review in result.reviews)
    shown: Counter[str] = Counter()
    for review in result.reviews:
        if shown[review.kind.value] < REVIEW_LOG_PER_KIND:
            shown[review.kind.value] += 1
            log.warning(LogEvent.NSE_LINK_REVIEW_NEEDED, msg=f"{review.kind}: {review.detail}", kind=review.kind.value)
    hidden = len(result.reviews) - sum(shown.values())
    more = f" (up to {REVIEW_LOG_PER_KIND} of each kind shown, and {hidden} more)" if hidden > 0 else ""
    by_kind = f" [{', '.join(f'{kind} {count}' for kind, count in sorted(kinds.items()))}]" if kinds else ""
    summary = (
        f"{days_read} of {days_total} days, {listings} listings, {len(result.instruments)} instruments, "
        f"{len(result.reviews)} to review{by_kind}{more}, {result.renames_outside} symbol changes outside the range"
    )
    if days_read == days_total:
        log.info(LogEvent.NSE_LINK_SUCCEEDED, msg=summary, **{LogField.ROWS: len(result.history)})
    else:
        log.warning(LogEvent.NSE_LINK_PARTIAL, msg=f"{summary}; days that failed are left as gaps, never bridged")


def link_check(days: list[date], fetch: Fetch) -> int:
    """Link `days` (every session in the range, from the exchange calendar) and report."""
    if not days:
        get_logger().error(LogEvent.NSE_LINK_NO_SESSIONS, msg="No NSE sessions in that range; nothing to link")
        return EXIT_FAILED
    try:
        renames = parse_symbol_changes(fetch(SYMBOL_CHANGES_URL))
    except AppError as err:
        get_logger().error(
            LogEvent.NSE_LINK_RENAMES_FAILED,
            msg=err.detail,
            **{LogField.CODE: err.code.value, LogField.URL: SYMBOL_CHANGES_URL},
        )
        return EXIT_FAILED
    tables, all_read = _read_days(days, fetch)
    if not tables:
        get_logger().error(LogEvent.NSE_LINK_PARTIAL, msg=f"0 of {len(days)} days could be read; nothing to link")
        return EXIT_FAILED
    listings, _ = listings_from_prices(tables)
    _report(link(listings, days, renames), len(tables), len(days), len(listings))
    return EXIT_OK if all_read else EXIT_FAILED
