"""Turn NSE's notices into one row per instrument, ex-date and kind of action.

All of a ticker's notices for one ex-date are read together. The same notice in two series is
one action; a final and an interim or special dividend on one day add up; one dividend worded
twice counts once. Whatever is unclear, contradictory, undated or cannot be linked to one
instrument becomes a review with its reason. Nothing is guessed.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from enum import StrEnum
from typing import Final

from quant.lake.nse.constants import ACTION_MOVED_MAX_DAYS, ACTIONS_SOURCE
from quant.lake.nse.identity import HistoryRow, Tickers
from quant.lake.nse.notices import Notice
from quant.lake.nse.purpose_words import Kind
from quant.lake.nse.purposes import NO_AMOUNT, Reading, classify


class Reason(StrEnum):
    UNCLEAR = "unclear"  # the purpose could not be read
    CONFLICT = "conflict"  # two notices for one day disagree
    NO_EX_DATE = "no_ex_date"
    MOVED = "moved"  # NSE gave it a later ex-date, where it counts; nothing to do
    LISTED_LATE = "listed_late"  # NSE first listed it after its ex-date
    NO_FACE_VALUE = "no_face_value"  # rights whose price is not known in full
    NOT_LINKED = "not_linked"  # no single instrument held the ticker that day


@dataclass(frozen=True)
class Action:
    instrument_id: str
    symbol: str
    ex_date: date
    kind: Kind
    cash: float | None = None
    new: int | None = None
    held: int | None = None
    face_before: float | None = None
    face_after: float | None = None
    premium: float | None = None
    issue_price: float | None = None  # rights: face value plus premium; None when the face value is not known
    purpose: str = ""
    possibly_cut: bool = False
    source: str = ACTIONS_SOURCE


@dataclass(frozen=True)
class ActionReview:
    reason: Reason
    symbol: str
    instrument_id: str | None
    ex_date: date | None
    record_date: date | None
    purpose: str
    detail: str


@dataclass
class ActionResult:
    actions: list[Action] = field(default_factory=list)
    reviews: list[ActionReview] = field(default_factory=list)


Read = tuple[str, Reading]
SWAPPED: Final = frozenset({Kind.CONSOLIDATION, Kind.CAPITAL_REDUCTION})


def build_actions(notices: Iterable[Notice], history: Sequence[HistoryRow]) -> ActionResult:
    tickers = Tickers(history)
    dated: dict[tuple[date, str], set[str]] = defaultdict(set)
    to_the_end: set[tuple[date, str]] = set()  # still listed on the ex-date itself
    undated: dict[tuple[str, str, date | None], date] = {}
    late: dict[tuple[date, str], set[str]] = defaultdict(set)
    for item in notices:
        if item.ex_date is not None and item.file_day > item.ex_date:
            late[(item.ex_date, item.symbol)].add(item.purpose)
        elif item.ex_date is not None:
            dated[(item.ex_date, item.symbol)].add(item.purpose)
            if item.file_day == item.ex_date:
                to_the_end.add((item.ex_date, item.symbol))
        else:
            key = (item.symbol, item.purpose, item.record_date)
            undated[key] = min(item.file_day, undated.get(key, item.file_day))
    result = ActionResult()
    for (ex_date, symbol), purposes in sorted(dated.items()):
        _one_day(symbol, ex_date, sorted(purposes), tickers, result)
    _drop_moved(result, to_the_end)
    _late_reviews(late, tickers, result)
    _undated_reviews(undated, dated, tickers, result)
    return result


def _one_day(symbol: str, ex_date: date, purposes: list[str], tickers: Tickers, result: ActionResult) -> None:
    reads = [(purpose, reading) for purpose in purposes if (reading := classify(purpose)).effects or reading.problem]
    if not reads:
        return  # meetings and other notices with no effect on the price
    instrument = tickers.on(symbol, ex_date)

    def review(reason: Reason, purpose: str, detail: str) -> None:
        result.reviews.append(ActionReview(reason, symbol, instrument, ex_date, None, purpose, detail))

    if instrument is None:
        review(Reason.NOT_LINKED, " + ".join(purposes), f"no single instrument traded as {symbol} around {ex_date}")
        return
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
    for kind in Kind:
        of_kind = [(p, r) for p, r in reads if any(effect.kind is kind for effect in r.effects)]
        if not of_kind:
            continue
        action = _merged(kind, of_kind, Action(instrument, symbol, ex_date, kind))
        if action is None:
            review(Reason.CONFLICT, " + ".join(p for p, _ in of_kind), f"different {kind} terms for one day")
        else:
            result.actions.append(action)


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


def _drop_moved(result: ActionResult, to_the_end: set[tuple[date, str]]) -> None:
    """An action NSE stopped listing before its ex-date and listed again, on the same terms, for a later one."""

    def terms(action: Action) -> Action:
        return replace(action, symbol="", ex_date=date.min, purpose="", possibly_cut=False)

    dates: dict[Action, list[date]] = defaultdict(list)
    for action in result.actions:
        dates[terms(action)].append(action.ex_date)
    kept = []
    for action in result.actions:
        limit = action.ex_date + timedelta(days=ACTION_MOVED_MAX_DAYS)
        later = [day for day in dates[terms(action)] if action.ex_date < day <= limit]
        if not later or (action.ex_date, action.symbol) in to_the_end:
            kept.append(action)
            continue
        detail = f"NSE moved it to {min(later)}, where it counts"
        result.reviews.append(
            ActionReview(
                Reason.MOVED, action.symbol, action.instrument_id, action.ex_date, None, action.purpose, detail
            )
        )
    result.actions[:] = kept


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


def _undated_reviews(
    undated: dict[tuple[str, str, date | None], date],
    dated: dict[tuple[date, str], set[str]],
    tickers: Tickers,
    result: ActionResult,
) -> None:
    """Notices that never got an ex-date; one that did later is already an action.

    When old shares are swapped for fewer new ones, NSE gives only a record date: the old shares
    stop trading then, and the change shows at the first trade in the new ones.
    """
    got_a_date = {(symbol, purpose, ex_date) for (ex_date, symbol), found in dated.items() for purpose in found}
    for (symbol, purpose, record), seen in sorted(undated.items(), key=lambda item: (item[1], item[0][:2])):
        reading = classify(purpose)
        last = record or date.max
        if not (reading.effects or reading.problem) or any(
            s == symbol and p == purpose and seen <= ex <= last for s, p, ex in got_a_date
        ):
            continue
        if record and {effect.kind for effect in reading.effects} & SWAPPED and tickers.on(symbol, record):
            _one_day(symbol, record, [purpose], tickers, result)
            continue
        detail = f"NSE gave no ex-date; first listed {seen}, record date {record or 'not given'}"
        instrument = tickers.on(symbol, record or seen)
        result.reviews.append(ActionReview(Reason.NO_EX_DATE, symbol, instrument, None, record, purpose, detail))
