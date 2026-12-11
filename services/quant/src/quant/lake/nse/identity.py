"""The records instrument linking works with: listings, symbol changes, and what comes out."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


@dataclass(frozen=True, order=True)
class Listing:
    """One (symbol, ISIN) pair and the first and last session it traded. ISIN is None before NSE published it."""

    symbol: str
    isin: str | None
    first: date
    last: date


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
