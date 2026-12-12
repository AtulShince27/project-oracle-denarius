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

from quant.lake.nse.constants import (
    HANDOVER_TOLERANCE_SESSIONS,
    INSTRUMENT_ID_FROM_ISIN,
    INSTRUMENT_ID_FROM_SYMBOL,
    INSTRUMENT_ID_FROM_SYMBOL_SERIES,
)
from quant.lake.nse.identity import (
    HistoryRow,
    Instrument,
    LinkResult,
    Listing,
    Rename,
    Review,
    ReviewKind,
    same_issuer,
)
from quant.lake.nse.overrides import LinkOverride, resolve
from quant.lake.unionfind import Groups

__all__ = ["HistoryRow", "Instrument", "LinkResult", "Listing", "Rename", "Review", "ReviewKind", "link"]


def _sort_key(item: Listing) -> tuple[date, str, str, str]:
    return (item.first, item.symbol, item.series or "", item.isin or "")


def _isin(item: Listing) -> str:
    return item.isin or "no ISIN"


def _by(listings: Sequence[Listing], attr: str, *, shares_only: bool = False) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = defaultdict(list)
    for i, item in enumerate(listings):
        key = getattr(item, attr)
        if key is not None and not (shares_only and item.series is not None):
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
        self.position = {day: i for i, day in enumerate(days)}
        self.groups = Groups(len(listings))
        self.reviews: list[Review] = []

    def review(self, kind: ReviewKind, detail: str) -> None:
        self.reviews.append(Review(kind, detail))

    def join_shared_isins(self) -> None:
        for positions in _by(self.listings, "isin").values():
            for other in positions[1:]:
                self.groups.join(positions[0], other)

    def join_continuations(self, changed_hands: set[tuple[str, date]]) -> None:
        """Join a share ticker's next listing to whichever earlier one ended last, if it starts the next session.

        Within the handover tolerance instead: the first ISIN after the no-ISIN years, or a split's new ISIN.
        """
        for symbol, positions in _by(self.listings, "symbol", shares_only=True).items():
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
                if self.groups.find(latest) == self.groups.find(b):
                    pass  # already one company (an owner override): nothing to decide
                elif not self._continues(earlier, later):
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

    def _missed(self, before: date, after: date) -> int:
        """Sessions strictly between two sessions; a day outside the calendar counts as too far."""
        if before not in self.position or after not in self.position:
            return HANDOVER_TOLERANCE_SESSIONS + 1
        return self.position[after] - self.position[before] - 1

    def _sessions(self, earlier: date, later: date) -> int:
        """How many sessions `later` is after `earlier` (1 = the next session)."""
        return self._missed(earlier, later) + 1

    def _continues(self, earlier: Listing, later: Listing) -> bool:
        missed = self._missed(earlier.last, later.first)
        paused = later.isin is not None and (earlier.isin is None or same_issuer(earlier.isin, later.isin))
        return missed == 0 or (paused and missed <= HANDOVER_TOLERANCE_SESSIONS)

    def join_renames(self, renames: Iterable[tuple[Rename, date]]) -> None:
        """Join a listed change when exactly one old and one new share listing fit its window."""
        by_symbol = _by(self.listings, "symbol", shares_only=True)
        for rename, start in renames:
            # The old ticker stops 1..tolerance+1 sessions before the change (its last day is
            # before it); the new one starts 0..tolerance sessions after (from the change day on).
            stops = range(1, HANDOVER_TOLERANCE_SESSIONS + 2)
            starts = range(HANDOVER_TOLERANCE_SESSIONS + 1)
            old = [i for i in by_symbol.get(rename.old, []) if self._sessions(self.listings[i].last, start) in stops]
            new = [i for i in by_symbol.get(rename.new, []) if self._sessions(start, self.listings[i].first) in starts]
            # Count candidates by company: listings already joined (shared ISIN, rule A) are one.
            old_groups = {self.groups.find(i) for i in old}
            new_groups = {self.groups.find(i) for i in new}
            if old_groups & new_groups:
                continue  # already one instrument
            if len(old_groups) == 1 and len(new_groups) == 1:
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

    def join_overrides(self, overrides: Iterable[LinkOverride]) -> None:
        """The owner's decisions come first; the rules then skip what they have already joined."""
        for override in overrides:
            positions = [resolve(ref, self.listings, where=override.where) for ref in override.listings]
            for other in positions[1:]:
                self.groups.join(positions[0], other)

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
    if first.series is not None:
        return INSTRUMENT_ID_FROM_SYMBOL_SERIES.format(symbol=first.symbol, series=first.series, first=first.first)
    return INSTRUMENT_ID_FROM_SYMBOL.format(symbol=first.symbol, first=first.first)


def _overlaps(instrument_id: str, members: Sequence[Listing]) -> list[Review]:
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
                    f"{instrument_id}: {earlier.symbol} ({_isin(earlier)}) and {later.symbol} ({_isin(later)}) "
                    f"both traded on {later.first}",
                )
            )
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


def link(
    listings: Iterable[Listing],
    sessions: Iterable[date],
    renames: Iterable[Rename],
    overrides: Iterable[LinkOverride] = (),
) -> LinkResult:
    """Link listings over `sessions`, the full trading calendar for the period, including days not read."""
    ordered = sorted(set(listings), key=_sort_key)
    days = sorted(set(sessions))
    if not days:
        return LinkResult([], [], [], len(list(renames)))
    changes, outside = _checkable(renames, days)
    linker = _Linker(ordered, days)
    linker.join_overrides(overrides)
    linker.join_shared_isins()
    linker.join_continuations({(r.old, start) for r, start in changes} | {(r.new, start) for r, start in changes})
    linker.join_renames(changes)

    history: list[HistoryRow] = []
    instruments: list[Instrument] = []
    reviews = linker.reviews
    for group in linker.members():
        instrument_id = _instrument_id(group)
        reviews.extend(_overlaps(instrument_id, group))
        history.extend(HistoryRow(instrument_id, m.symbol, m.isin, m.first, m.last, m.series) for m in group)
        instruments.append(Instrument(instrument_id, min(m.first for m in group), max(m.last for m in group)))
    history.sort(key=lambda h: (h.instrument_id, h.valid_from, h.symbol))
    instruments.sort(key=lambda i: i.instrument_id)
    return LinkResult(history, instruments, sorted(reviews), outside)
