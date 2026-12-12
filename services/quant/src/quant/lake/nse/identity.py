"""The records instrument linking works with: listings, symbol changes, and what comes out."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from quant.lake.nse.constants import ISIN_ISSUER_AND_TYPE_LENGTH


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


def same_issuer(a: str, b: str) -> bool:
    """Same issuer code and security type: a split's new ISIN, not another company's."""
    return a[:ISIN_ISSUER_AND_TYPE_LENGTH] == b[:ISIN_ISSUER_AND_TYPE_LENGTH]
