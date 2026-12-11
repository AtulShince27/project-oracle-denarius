"""Turn daily price tables into listings: one security's run on a ticker, first to last session.

Shares (series EQ, BE, BZ) are keyed by (symbol, ISIN): a move between those series is
the same listing. Every other series is a separate security keyed by (symbol, series,
ISIN), so a company's bonds never blend with its shares or with each other.

With an ISIN, one key is one listing however long it pauses, since the ISIN proves
identity. Without one (the CM files before 2011-06-22) nothing proves that a ticker back
after a long absence is the same security, so an absence longer than
NO_ISIN_MAX_GAP_SESSIONS starts a new listing and the linker decides, sending anything
doubtful to review. Shorter absences are normal: the files list only what traded that day.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from typing import cast

import pyarrow as pa
import pyarrow.compute as pc

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.constants import NO_ISIN_MAX_GAP_SESSIONS, SHARE_SERIES
from quant.lake.nse.identity import Listing

IDENTITY_COLUMNS = ["date", "symbol", "series", "isin"]
GROUP = "group"  # null for shares, the series code otherwise
KEY_COLUMNS = ["symbol", GROUP, "isin"]


def _identity_rows(tables: Iterable[pa.Table]) -> pa.Table | None:
    parts = [t.select(IDENTITY_COLUMNS) for t in tables]
    if not parts:
        return None
    days = pa.concat_tables(parts)
    if days.column("date").null_count:
        raise AppError(ErrorCode.NSE_FORMAT_UNKNOWN, "A price row has no date; the parser should never allow this.")
    series = days.column("series")
    is_share = pc.is_in(series, value_set=pa.array(sorted(SHARE_SERIES)))
    return days.append_column(GROUP, pc.if_else(is_share, pa.scalar(None, pa.string()), series))


def _runs(days_traded: list[date], position: dict[date, int]) -> list[tuple[date, date]]:
    """Split a ticker's trading days wherever it was absent for more than the allowed gap."""
    runs: list[tuple[date, date]] = []
    start = previous = days_traded[0]
    for day in days_traded[1:]:
        if position[day] - position[previous] - 1 > NO_ISIN_MAX_GAP_SESSIONS:
            runs.append((start, previous))
            start = day
        previous = day
    runs.append((start, previous))
    return runs


def listings_from_prices(tables: Iterable[pa.Table]) -> tuple[list[Listing], list[date]]:
    """Every listing in the tables, and every session they cover, in date order."""
    days = _identity_rows(tables)
    if days is None:
        return [], []
    # Dates were checked for nulls above, and the parser never lets a symbol be empty.
    sessions = sorted(set(cast(list[date], days.column("date").to_pylist())))
    position = {day: i for i, day in enumerate(sessions)}
    listings: list[Listing] = []
    for row in days.group_by(KEY_COLUMNS).aggregate([("date", "min"), ("date", "max")]).to_pylist():
        if row["isin"] is not None:
            listings.append(Listing(row["symbol"], row["isin"], row["date_min"], row["date_max"], row[GROUP]))
    no_isin = days.filter(pc.is_null(days.column("isin")))
    traded: dict[tuple[str, str | None], set[date]] = defaultdict(set)
    symbols = cast(list[str], no_isin.column("symbol").to_pylist())
    groups = cast(list[str | None], no_isin.column(GROUP).to_pylist())
    for symbol, group, day in zip(symbols, groups, cast(list[date], no_isin.column("date").to_pylist()), strict=True):
        traded[(symbol, group)].add(day)
    for (symbol, group), days_traded in traded.items():
        listings.extend(Listing(symbol, None, a, b, group) for a, b in _runs(sorted(days_traded), position))
    return listings, sessions
