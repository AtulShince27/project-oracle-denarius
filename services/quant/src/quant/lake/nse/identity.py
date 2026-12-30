"""The records instrument linking works with: listings, symbol changes, and what comes out."""

import itertools
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from quant.lake.nse.constants import ACTION_LINK_MAX_DAYS, ACTION_SERIES, ISIN_ISSUER_AND_TYPE_LENGTH


@dataclass(frozen=True)
class Listing:
    """One security's run on a ticker: symbol, ISIN (None before NSE published it), first and last session.

    `series` is None for shares (EQ, BE, BZ: a move between them is the same listing) and the
    series code for everything else (bonds, warrants...), which are separate securities.
    """

    symbol: str
    isin: str | None
    first: date
    last: date
    series: str | None = None


@dataclass(frozen=True)
class Rename:
    old: str
    new: str
    effective: date  # as NSE lists it; may fall on a non-trading day


class ReviewKind(StrEnum):
    SYMBOL_REUSED_AFTER_GAP = "symbol_reused_after_gap"
    SYMBOL_REUSED_AT_CHANGE = "symbol_reused_at_change"
    SYMBOL_OVERLAPS = "symbol_overlaps"
    RENAME_NOT_MATCHED = "rename_not_matched"
    OVERLAPPING_LISTINGS = "overlapping_listings"


@dataclass(frozen=True, order=True)
class Review:
    kind: ReviewKind
    detail: str


@dataclass(frozen=True)
class HistoryRow:
    instrument_id: str
    symbol: str
    isin: str | None
    valid_from: date
    valid_to: date
    series: str | None = None


@dataclass(frozen=True)
class Instrument:
    instrument_id: str
    first_date: date
    last_date: date


@dataclass(frozen=True)
class LinkResult:
    history: list[HistoryRow]
    instruments: list[Instrument]
    reviews: list[Review]
    renames_outside: int  # symbol changes dated outside the sessions linked, so not checkable here


class Tickers:
    """Which instrument a share ticker meant on a given day."""

    def __init__(self, history: Sequence[HistoryRow]) -> None:
        self._rows: dict[str, list[HistoryRow]] = defaultdict(list)
        for row in history:
            if row.series is None or row.series in ACTION_SERIES:
                self._rows[row.symbol].append(row)

    def on(self, symbol: str, day: date) -> str | None:
        """The one instrument trading as `symbol` on `day`, or just before or after it when it did not trade."""
        rows = self._rows.get(symbol, [])
        trading = {row.instrument_id for row in rows if row.valid_from <= day <= row.valid_to}
        if trading:
            return trading.pop() if len(trading) == 1 else None
        near = {
            row.instrument_id
            for row in rows
            if 0 < (day - row.valid_to).days <= ACTION_LINK_MAX_DAYS
            or 0 < (row.valid_from - day).days <= ACTION_LINK_MAX_DAYS
        }
        return near.pop() if len(near) == 1 else None


def same_issuer(a: str, b: str) -> bool:
    """Same issuer code and security type: a split's new ISIN, not another company's."""
    return a[:ISIN_ISSUER_AND_TYPE_LENGTH] == b[:ISIN_ISSUER_AND_TYPE_LENGTH]


def isin_text(item: Listing) -> str:
    return item.isin or "no ISIN"


def overlap_reviews(instrument_id: str, members: Sequence[Listing]) -> list[Review]:
    """Members trading on the same day under different tickers or ISINs: a contradiction worth a look.

    The same ticker and ISIN in two series at once (a share also in a block-deal series) is one
    security in two venues, not a conflict.
    """
    reviews: list[Review] = []
    for earlier, later in itertools.combinations(members, 2):
        same_security = earlier.symbol == later.symbol and earlier.isin is not None and earlier.isin == later.isin
        if later.first <= earlier.last and not same_security:
            reviews.append(
                Review(
                    ReviewKind.OVERLAPPING_LISTINGS,
                    f"{instrument_id}: {earlier.symbol} ({isin_text(earlier)}) and {later.symbol} ({isin_text(later)}) "
                    f"both traded on {later.first}",
                )
            )
    return reviews
