"""Turn NSE's notices into one row per instrument, ex-date and kind of action.

All of a company's notices for one ex-date are read together, under whatever ticker NSE listed
them. The same notice in two series is one action; a final and an interim or special dividend on
one day add up; one dividend worded twice counts once. When old shares are swapped for fewer new
ones, NSE gives only a record date: the old shares stop trading then, and the change shows at the
first trade in the new ones. Whatever is unclear, contradictory, undated or cannot be linked to
one instrument becomes a review with its reason. Nothing is guessed.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Final

from quant.lake.nse.action_types import Action, ActionResult, ActionReview, Reason
from quant.lake.nse.identity import HistoryRow, Tickers
from quant.lake.nse.notices import Notice
from quant.lake.nse.purpose_words import Kind
from quant.lake.nse.purposes import NO_AMOUNT, Reading, classify
from quant.lake.nse.repeats import Found, settle_repeats

__all__ = ["Action", "ActionResult", "ActionReview", "Reason", "build_actions"]

Read = tuple[str, Reading]
SWAPPED: Final = frozenset({Kind.CONSOLIDATION, Kind.CAPITAL_REDUCTION})


@dataclass
class _Day:
    """What NSE listed about one company for one ex-date."""

    ex_date: date
    symbol: str
    instrument: str | None
    purposes: set[str] = field(default_factory=set)
    on_the_day: set[str] = field(default_factory=set)  # those still listed on the ex-date itself
    records: set[date] = field(default_factory=set)

    def add(self, item: Notice) -> None:
        self.purposes.add(item.purpose)
        if item.file_day == self.ex_date:
            self.on_the_day.add(item.purpose)
            self.symbol = item.symbol  # after a rename that day, the new ticker
        if item.record_date:
            self.records.add(item.record_date)


def build_actions(notices: Iterable[Notice], history: Sequence[HistoryRow]) -> ActionResult:
    tickers = Tickers(history)
    days: dict[tuple[date, str], _Day] = {}
    undated: dict[tuple[str, str, date | None], Notice] = {}
    late: dict[tuple[date, str], set[str]] = defaultdict(set)

    def listed(item: Notice, ex_date: date) -> None:
        instrument = tickers.on(item.symbol, ex_date)
        key = (ex_date, instrument or item.symbol)
        days.setdefault(key, _Day(ex_date, item.symbol, instrument)).add(item)

    for item in notices:
        if item.ex_date is None:
            same = undated.setdefault((item.symbol, item.purpose, item.record_date), item)
            first = min(item.file_day, same.file_day)
            undated[(item.symbol, item.purpose, item.record_date)] = replace(
                same, file_day=first, stood=item.stood or same.stood
            )
        elif item.file_day > item.ex_date:
            late[(item.ex_date, item.symbol)].add(item.purpose)
        else:
            listed(item, item.ex_date)
    result = ActionResult()
    for item in _without_a_later_date(undated.values(), days.values()):
        kinds = {effect.kind for effect in classify(item.purpose).effects}
        if kinds & SWAPPED and item.stood and item.record_date and tickers.on(item.symbol, item.record_date):
            listed(item, item.record_date)
        else:
            _undated_review(item, tickers, result)
    found = [action for _, day in sorted(days.items(), key=lambda entry: entry[0]) for action in _one_day(day, result)]
    settle_repeats(found, result)
    _late_reviews(late, tickers, result)
    return result


def _one_day(day: _Day, result: ActionResult) -> list[Found]:
    reads = [
        (purpose, reading)
        for purpose in sorted(day.purposes)
        if (reading := classify(purpose)).effects or reading.problem
    ]
    if not reads:
        return []  # meetings and other notices with no effect on the price

    def review(reason: Reason, purpose: str, detail: str) -> None:
        result.reviews.append(ActionReview(reason, day.symbol, day.instrument, day.ex_date, None, purpose, detail))

    if day.instrument is None:
        detail = f"no single instrument traded as {day.symbol} around {day.ex_date}"
        review(Reason.NOT_LINKED, " + ".join(sorted(day.purposes)), detail)
        return []
    paid = {
        name
        for _, reading in reads
        if any(effect.kind is Kind.DIVIDEND for effect in reading.effects)
        for name in reading.dividends
    }
    for purpose, reading in reads:
        # "INTERIM DIVIDEND" beside "INT DIV - RS 5" is the same dividend, and the other notice has its amount.
        if reading.problem and not (reading.problem == NO_AMOUNT and reading.dividends <= paid):
            review(Reason.UNCLEAR, purpose, reading.problem)
    found = []
    for kind in Kind:
        of_kind = [(p, r) for p, r in reads if any(effect.kind is kind for effect in r.effects)]
        if not of_kind:
            continue
        action = _merged(kind, of_kind, Action(day.instrument, day.symbol, day.ex_date, kind))
        if action is None:
            review(Reason.CONFLICT, " + ".join(p for p, _ in of_kind), f"different {kind} terms for one day")
        else:
            to_the_end = any(purpose in day.on_the_day for purpose, _ in of_kind)
            found.append(Found(action, to_the_end, frozenset(day.records)))
    return found


def _merged(kind: Kind, reads: list[Read], blank: Action) -> Action | None:
    """The one action these notices describe; None when they contradict each other."""
    effects = [next(effect for effect in reading.effects if effect.kind is kind) for _, reading in reads]
    first, cash = effects[0], effects[0].cash
    if len(set(effects)) > 1 or (kind is Kind.DIVIDEND and _separate(reads)):
        if kind is not Kind.DIVIDEND or not _separate(reads):
            return None
        cash = round(sum(effect.cash or 0 for effect in effects), 4)
    return replace(
        blank,
        cash=cash,
        new=first.new,
        held=first.held,
        face_before=first.face_before,
        face_after=first.face_after,
        premium=first.premium,
        purpose=" + ".join(purpose for purpose, _ in reads),
        possibly_cut=any(reading.possibly_cut for _, reading in reads),
    )


def _separate(reads: list[Read]) -> bool:
    """Whether every notice names its own dividend (final, interim, special): then all of them are paid."""
    names = [name for _, reading in reads for name in reading.dividends]
    return len(reads) > 1 and len(names) == len(set(names))


def _late_reviews(late: dict[tuple[date, str], set[str]], tickers: Tickers, result: ActionResult) -> None:
    for (ex_date, symbol), purposes in sorted(late.items()):
        for purpose in sorted(purposes):
            reading = classify(purpose)
            if reading.effects or reading.problem:
                instrument = tickers.on(symbol, ex_date)
                detail = "NSE first listed this after its ex-date"
                result.reviews.append(
                    ActionReview(Reason.LISTED_LATE, symbol, instrument, ex_date, None, purpose, detail)
                )


def _without_a_later_date(undated: Iterable[Notice], days: Iterable[_Day]) -> list[Notice]:
    """The undated notices that say something and never got an ex-date in the same words."""
    dated = {(day.symbol, purpose, day.ex_date) for day in days for purpose in day.purposes}
    kept = []
    for item in sorted(undated, key=lambda notice: (notice.file_day, notice.symbol, notice.purpose)):
        reading, last = classify(item.purpose), item.record_date or date.max
        got_one = any(s == item.symbol and p == item.purpose and item.file_day <= ex <= last for s, p, ex in dated)
        if (reading.effects or reading.problem) and not got_one:
            kept.append(item)
    return kept


def _undated_review(item: Notice, tickers: Tickers, result: ActionResult) -> None:
    record = item.record_date
    detail = f"NSE gave no ex-date; first listed {item.file_day}, record date {record or 'not given'}"
    instrument = tickers.on(item.symbol, record or item.file_day)
    result.reviews.append(ActionReview(Reason.NO_EX_DATE, item.symbol, instrument, None, record, item.purpose, detail))
