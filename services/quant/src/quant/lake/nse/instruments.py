"""One stable id per NSE company, across ticker renames, ISIN changes and the no-ISIN years.

Listings (see listings.py) join into one instrument only by mechanical rules:

1. they share an ISIN (a rename);
2. they share a symbol and one starts on the very next session after the other
   ends (an ISIN change after a split, or the ISIN columns appearing), unless
   NSE's symbol-change list says that symbol changed hands on that session;
3. NSE's symbol-change list says old became new on a session that lines up.

Anything that looks like a link but breaks a rule (a symbol back after a gap,
a symbol taken over on the day of a listed change, two securities sharing a
symbol at once, a listed change that does not line up, two listings of one
instrument trading on the same day) is never guessed: it is returned for review.
Symbol changes dated outside the sessions given cannot be checked and are counted.
"""

import bisect
import itertools
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date

from quant.lake.nse.constants import INSTRUMENT_ID_FROM_ISIN, INSTRUMENT_ID_FROM_SYMBOL
from quant.lake.nse.identity import (
    HistoryRow,
    Instrument,
    LinkResult,
    Listing,
    Rename,
    Review,
    ReviewKind,
)

__all__ = ["HistoryRow", "Instrument", "LinkResult", "Listing", "Rename", "Review", "ReviewKind", "link"]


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


def _isin(item: Listing) -> str:
    return item.isin or "no ISIN"


def _by(listings: Sequence[Listing], attr: str) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = defaultdict(list)
    for i, item in enumerate(listings):
        key = getattr(item, attr)
        if key is not None:
            groups[key].append(i)
    return groups


def _first_session_from(day: date, days: Sequence[date]) -> date | None:
    """NSE may date a change on a weekend or holiday; it takes effect from the next session."""
    position = bisect.bisect_left(days, day)
    return days[position] if position < len(days) else None


class _Linker:
    def __init__(self, listings: Sequence[Listing], days: Sequence[date]) -> None:
        self.listings = listings
        self.after = dict(itertools.pairwise(days))
        self.groups = _Groups(len(listings))
        self.reviews: list[Review] = []

    def review(self, kind: ReviewKind, detail: str) -> None:
        self.reviews.append(Review(kind, detail))

    def join_shared_isins(self) -> None:
        for positions in _by(self.listings, "isin").values():
            for other in positions[1:]:
                self.groups.join(positions[0], other)

    def join_continuations(self, changed_hands: set[tuple[str, date]]) -> None:
        """Join a symbol's next listing to whichever earlier one ended last, if it starts the next session."""
        for symbol, positions in _by(self.listings, "symbol").items():
            latest = positions[0]
            for b in positions[1:]:
                earlier, later = self.listings[latest], self.listings[b]
                if later.first <= earlier.last:
                    self.review(
                        ReviewKind.SYMBOL_OVERLAPS,
                        f"{symbol}: {_isin(earlier)} until {earlier.last} and {_isin(later)} from {later.first}; "
                        "kept apart",
                    )
                    latest = b if later.last > earlier.last else latest
                    continue
                if self.after.get(earlier.last) != later.first:
                    self.review(
                        ReviewKind.SYMBOL_REUSED_AFTER_GAP,
                        f"{symbol}: {_isin(earlier)} until {earlier.last}, {_isin(later)} from {later.first}; "
                        "kept apart",
                    )
                elif (symbol, later.first) in changed_hands:
                    self.review(
                        ReviewKind.SYMBOL_REUSED_AT_CHANGE,
                        f"{symbol} changed hands on {later.first} (symbol-change list); {_isin(later)} kept apart",
                    )
                else:
                    self.groups.join(latest, b)
                latest = b

    def join_renames(self, renames: Iterable[tuple[Rename, date]]) -> None:
        by_symbol = _by(self.listings, "symbol")
        for rename, start in renames:
            old = [i for i in by_symbol.get(rename.old, []) if self.after.get(self.listings[i].last) == start]
            new = [i for i in by_symbol.get(rename.new, []) if self.listings[i].first == start]
            if len(old) == 1 and len(new) == 1:
                self.groups.join(old[0], new[0])
            else:
                found = f"{self._span(rename.old, by_symbol, 'last')}; {self._span(rename.new, by_symbol, 'first')}"
                self.review(
                    ReviewKind.RENAME_NOT_MATCHED, f"{rename.old} -> {rename.new} on {start}: {found}; not linked"
                )

    def _span(self, symbol: str, by_symbol: dict[str, list[int]], end: str) -> str:
        """Where a symbol actually traded, so a change that did not line up can be judged."""
        days = sorted(getattr(self.listings[i], end) for i in by_symbol.get(symbol, []))
        if not days:
            return f"{symbol} never traded"
        return f"{symbol} {end} traded {', '.join(str(d) for d in days)}"

    def members(self) -> list[list[Listing]]:
        grouped: dict[int, list[Listing]] = defaultdict(list)
        for i, item in enumerate(self.listings):
            grouped[self.groups.find(i)].append(item)
        return list(grouped.values())


def _instrument_id(members: Sequence[Listing]) -> str:
    with_isin = [m for m in members if m.isin is not None]
    if with_isin:
        return INSTRUMENT_ID_FROM_ISIN.format(isin=min(with_isin, key=_sort_key).isin)
    first = min(members, key=_sort_key)
    return INSTRUMENT_ID_FROM_SYMBOL.format(symbol=first.symbol, first=first.first)


def _overlaps(instrument_id: str, members: Sequence[Listing]) -> list[Review]:
    """Every member that starts before the longest-running earlier member has ended."""
    reviews: list[Review] = []
    widest = members[0]
    for later in members[1:]:
        if later.first <= widest.last:
            reviews.append(
                Review(
                    ReviewKind.OVERLAPPING_LISTINGS,
                    f"{instrument_id}: {widest.symbol} and {later.symbol} both traded on {later.first}",
                )
            )
        widest = later if later.last > widest.last else widest
    return reviews


def _checkable(renames: Iterable[Rename], days: Sequence[date]) -> tuple[list[tuple[Rename, date]], int]:
    """Changes whose first session lies after the first day given; the rest cannot be checked here."""
    inside: list[tuple[Rename, date]] = []
    outside = 0
    for rename in renames:
        start = _first_session_from(rename.effective, days)
        if start is None or start <= days[0]:
            outside += 1
        else:
            inside.append((rename, start))
    return inside, outside


def link(listings: Iterable[Listing], sessions: Iterable[date], renames: Iterable[Rename]) -> LinkResult:
    """Link listings over `sessions`, the full trading calendar for the period, including days not read."""
    ordered = sorted(set(listings), key=_sort_key)
    days = sorted(set(sessions))
    if not days:
        return LinkResult([], [], [], len(list(renames)))
    changes, outside = _checkable(renames, days)
    linker = _Linker(ordered, days)
    linker.join_shared_isins()
    linker.join_continuations({(r.old, start) for r, start in changes} | {(r.new, start) for r, start in changes})
    linker.join_renames(changes)

    history: list[HistoryRow] = []
    instruments: list[Instrument] = []
    reviews = linker.reviews
    for group in linker.members():
        instrument_id = _instrument_id(group)
        reviews.extend(_overlaps(instrument_id, group))
        history.extend(HistoryRow(instrument_id, m.symbol, m.isin, m.first, m.last) for m in group)
        instruments.append(Instrument(instrument_id, min(m.first for m in group), max(m.last for m in group)))
    history.sort(key=lambda h: (h.instrument_id, h.valid_from, h.symbol))
    instruments.sort(key=lambda i: i.instrument_id)
    return LinkResult(history, instruments, sorted(reviews), outside)
