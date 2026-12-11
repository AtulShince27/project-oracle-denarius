"""One stable id per NSE company, across ticker renames, ISIN changes and the no-ISIN years.

A listing is one (symbol, ISIN) pair with the first and last session it traded;
the early CM files have no ISIN, so their listings carry None. Listings join
into one instrument only by mechanical rules:

1. they share an ISIN (a rename);
2. they share a symbol and one starts on the very next session after the other
   ends (an ISIN change after a split, or the ISIN columns appearing);
3. NSE's symbol-change list says old became new on a session that lines up.

Anything that looks like a link but breaks a rule (a symbol back after a gap,
a listed change that does not line up, two listings of one instrument trading
on the same day) is never guessed: it is returned for review.
"""

import bisect
import itertools
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

import pyarrow as pa

from quant.lake.nse.constants import INSTRUMENT_ID_FROM_ISIN, INSTRUMENT_ID_FROM_SYMBOL

LISTING_KEYS = ["symbol", "isin"]


@dataclass(frozen=True, order=True)
class Listing:
    symbol: str
    isin: str | None
    first: date
    last: date


@dataclass(frozen=True)
class Rename:
    old: str
    new: str
    effective: date  # the first session under the new symbol


class ReviewKind(StrEnum):
    SYMBOL_REUSED_AFTER_GAP = "symbol_reused_after_gap"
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


def listings_from_prices(tables: Iterable[pa.Table]) -> tuple[list[Listing], list[date]]:
    """Each (symbol, ISIN) pair's first and last session, and every session seen.

    Series is ignored: a stock moved from EQ to BE is the same listing. Only the
    three identity columns are kept from each day, so 20 years fit in memory.
    """
    days = pa.concat_tables(t.select(["date", *LISTING_KEYS]) for t in tables)
    spans = days.group_by(LISTING_KEYS).aggregate([("date", "min"), ("date", "max")]).to_pylist()
    listings = [Listing(r["symbol"], r["isin"], r["date_min"], r["date_max"]) for r in spans]
    sessions = sorted({d for d in days.column("date").to_pylist() if isinstance(d, date)})
    return listings, sessions


class _Groups:
    """Union-find over listing positions."""

    def __init__(self, size: int) -> None:
        self._parent = list(range(size))

    def find(self, i: int) -> int:
        while self._parent[i] != i:
            self._parent[i] = self._parent[self._parent[i]]
            i = self._parent[i]
        return i

    def join(self, a: int, b: int) -> None:
        self._parent[self.find(b)] = self.find(a)


def _sort_key(item: Listing) -> tuple[date, str, str]:
    return (item.first, item.symbol, item.isin or "")


def _by(listings: Sequence[Listing], attr: str) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = defaultdict(list)
    for i, item in enumerate(listings):
        key = getattr(item, attr)
        if key is not None:
            groups[key].append(i)
    return groups


def _join_shared_isins(listings: Sequence[Listing], groups: _Groups) -> None:
    for positions in _by(listings, "isin").values():
        for other in positions[1:]:
            groups.join(positions[0], other)


def _join_symbol_continuations(
    listings: Sequence[Listing], groups: _Groups, after: dict[date, date], reviews: list[Review]
) -> None:
    """Join a symbol's next listing to whichever earlier listing ended last, if it starts the next session."""
    for symbol, positions in _by(listings, "symbol").items():
        latest = positions[0]  # the earlier listing that ended last so far
        for b in positions[1:]:
            earlier, later = listings[latest], listings[b]
            if later.first <= earlier.last:
                # Overlapping: two securities sharing a symbol, never joined on symbol alone.
                latest = b if later.last > earlier.last else latest
                continue
            if after.get(earlier.last) == later.first:
                groups.join(latest, b)
            else:
                reviews.append(
                    Review(
                        ReviewKind.SYMBOL_REUSED_AFTER_GAP,
                        f"{symbol}: {earlier.isin or 'no ISIN'} until {earlier.last}, "
                        f"{later.isin or 'no ISIN'} from {later.first}; kept apart",
                    )
                )
            latest = b


def _first_session_from(day: date, days: Sequence[date]) -> date | None:
    """NSE may date a change on a weekend or holiday; it takes effect from the next session."""
    position = bisect.bisect_left(days, day)
    return days[position] if position < len(days) else None


def _join_renames(
    listings: Sequence[Listing],
    groups: _Groups,
    days: Sequence[date],
    renames: Iterable[Rename],
    reviews: list[Review],
) -> None:
    by_symbol = _by(listings, "symbol")
    after = dict(itertools.pairwise(days))
    for rename in renames:
        start = _first_session_from(rename.effective, days)
        old = [i for i in by_symbol.get(rename.old, []) if start and after.get(listings[i].last) == start]
        new = [i for i in by_symbol.get(rename.new, []) if listings[i].first == start]
        if len(old) == 1 and len(new) == 1:
            groups.join(old[0], new[0])
        else:
            reviews.append(
                Review(ReviewKind.RENAME_NOT_MATCHED, f"{rename.old} -> {rename.new} on {rename.effective}; not linked")
            )


def _instrument_id(members: Sequence[Listing]) -> str:
    with_isin = [m for m in members if m.isin is not None]
    if with_isin:
        return INSTRUMENT_ID_FROM_ISIN.format(isin=min(with_isin, key=_sort_key).isin)
    first = min(members, key=_sort_key)
    return INSTRUMENT_ID_FROM_SYMBOL.format(symbol=first.symbol, first=first.first)


def _overlaps(instrument_id: str, members: Sequence[Listing]) -> list[Review]:
    reviews: list[Review] = []
    for earlier, later in itertools.pairwise(members):
        if later.first <= earlier.last:
            reviews.append(
                Review(
                    ReviewKind.OVERLAPPING_LISTINGS,
                    f"{instrument_id}: {earlier.symbol} and {later.symbol} both traded on {later.first}",
                )
            )
    return reviews


def link(listings: Iterable[Listing], sessions: Iterable[date], renames: Iterable[Rename]) -> LinkResult:
    ordered = sorted(set(listings), key=_sort_key)
    days = sorted(set(sessions))
    after = dict(itertools.pairwise(days))
    groups = _Groups(len(ordered))
    reviews: list[Review] = []
    _join_shared_isins(ordered, groups)
    _join_symbol_continuations(ordered, groups, after, reviews)
    _join_renames(ordered, groups, days, renames, reviews)

    members: dict[int, list[Listing]] = defaultdict(list)
    for i, item in enumerate(ordered):
        members[groups.find(i)].append(item)
    history: list[HistoryRow] = []
    instruments: list[Instrument] = []
    for group in members.values():
        instrument_id = _instrument_id(group)
        reviews.extend(_overlaps(instrument_id, group))
        history.extend(HistoryRow(instrument_id, m.symbol, m.isin, m.first, m.last) for m in group)
        instruments.append(Instrument(instrument_id, min(m.first for m in group), max(m.last for m in group)))
    history.sort(key=lambda h: (h.instrument_id, h.valid_from, h.symbol))
    instruments.sort(key=lambda i: i.instrument_id)
    return LinkResult(history, instruments, sorted(reviews))
