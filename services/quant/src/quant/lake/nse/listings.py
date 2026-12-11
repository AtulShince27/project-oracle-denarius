"""Turn daily price tables into listings: (symbol, ISIN) pairs with their first and last session.

Series is ignored: a stock moved from EQ to BE is the same listing. With an
ISIN, one pair is one listing however long it pauses, since the ISIN proves
identity. Without one (the early CM files) nothing proves that a ticker back
after a long absence is the same company, so an absence longer than
NO_ISIN_MAX_GAP_SESSIONS starts a new listing and the linker decides, sending
anything doubtful to review. Shorter absences are normal: the files list only
securities that traded that day.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from typing import cast

import pyarrow as pa
import pyarrow.compute as pc

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.constants import NO_ISIN_MAX_GAP_SESSIONS
from quant.lake.nse.identity import Listing

IDENTITY_COLUMNS = ["date", "symbol", "isin"]


def _identity_rows(tables: Iterable[pa.Table]) -> pa.Table | None:
    parts = [t.select(IDENTITY_COLUMNS) for t in tables]
    if not parts:
        return None
    days = pa.concat_tables(parts)
    if days.column("date").null_count:
        raise AppError(ErrorCode.NSE_FORMAT_UNKNOWN, "A price row has no date; the parser should never allow this.")
    return days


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
    traded_without_isin: dict[str, set[date]] = defaultdict(set)
    for row in days.group_by(IDENTITY_COLUMNS[1:]).aggregate([("date", "min"), ("date", "max")]).to_pylist():
        if row["isin"] is not None:
            listings.append(Listing(row["symbol"], row["isin"], row["date_min"], row["date_max"]))
    no_isin = days.filter(pc.is_null(days.column("isin")))
    symbols = cast(list[str], no_isin.column("symbol").to_pylist())
    traded_days = cast(list[date], no_isin.column("date").to_pylist())
    for symbol, day in zip(symbols, traded_days, strict=True):
        traded_without_isin[symbol].add(day)
    for symbol, traded in traded_without_isin.items():
        listings.extend(Listing(symbol, None, first, last) for first, last in _runs(sorted(traded), position))
    return listings, sessions
