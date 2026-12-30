"""Turn NSE's notices into one row per instrument, ex-date and kind of action.

All of a ticker's notices for one ex-date are read together. The same notice in two series is
one action; a final and an interim or special dividend on one day add up; one dividend worded
twice counts once. Whatever is unclear, contradictory, undated or cannot be linked to one
instrument becomes a review with its reason. Nothing is guessed.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from enum import StrEnum

from quant.lake.nse.constants import ACTION_LINK_MAX_DAYS, ACTION_SERIES, ACTIONS_SOURCE
from quant.lake.nse.identity import HistoryRow
from quant.lake.nse.notices import Notice
from quant.lake.nse.purpose_words import Kind
from quant.lake.nse.purposes import NO_AMOUNT, Reading, classify


class Reason(StrEnum):
    UNCLEAR = "unclear"  # the purpose could not be read
    CONFLICT = "conflict"  # two notices for one day disagree
    NO_EX_DATE = "no_ex_date"
    LISTED_LATE = "listed_late"  # NSE first listed it after its ex-date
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


def build_actions(notices: Iterable[Notice], history: Sequence[HistoryRow]) -> ActionResult:
    listings: dict[str, list[HistoryRow]] = defaultdict(list)
    for row in history:
        if row.series is None or row.series in ACTION_SERIES:
            listings[row.symbol].append(row)
    dated: dict[tuple[date, str], set[str]] = defaultdict(set)
    undated: dict[tuple[str, str, date | None], date] = {}
    late: dict[tuple[date, str], set[str]] = defaultdict(set)
    for item in notices:
        if item.ex_date is not None and item.file_day > item.ex_date:
            late[(item.ex_date, item.symbol)].add(item.purpose)
        elif item.ex_date is not None:
            dated[(item.ex_date, item.symbol)].add(item.purpose)
        else:
            key = (item.symbol, item.purpose, item.record_date)
            undated[key] = min(item.file_day, undated.get(key, item.file_day))
    result = ActionResult()
    for (ex_date, symbol), purposes in sorted(dated.items()):
        _one_day(symbol, ex_date, sorted(purposes), listings[symbol], result)
    _late_reviews(late, listings, result)
    _undated_reviews(undated, dated, listings, result)
    return result


def _one_day(symbol: str, ex_date: date, purposes: list[str], listings: list[HistoryRow], result: ActionResult) -> None:
    reads = [(purpose, reading) for purpose in purposes if (reading := classify(purpose)).effects or reading.problem]
    if not reads:
        return  # meetings and other notices with no effect on the price
    instrument = _instrument(listings, ex_date)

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


def _instrument(listings: list[HistoryRow], day: date) -> str | None:
    """The instrument trading under the ticker on `day`, or just before and after it when it did not trade."""
    on_day = {row.instrument_id for row in listings if row.valid_from <= day <= row.valid_to}
    if on_day:
        return on_day.pop() if len(on_day) == 1 else None
    near = {
        row.instrument_id
        for row in listings
        if 0 < (day - row.valid_to).days <= ACTION_LINK_MAX_DAYS
        or 0 < (row.valid_from - day).days <= ACTION_LINK_MAX_DAYS
    }
    return near.pop() if len(near) == 1 else None


def _late_reviews(
    late: dict[tuple[date, str], set[str]], listings: dict[str, list[HistoryRow]], result: ActionResult
) -> None:
    for (ex_date, symbol), purposes in sorted(late.items()):
        for purpose in sorted(purposes):
            reading = classify(purpose)
            if reading.effects or reading.problem:
                instrument = _instrument(listings[symbol], ex_date)
                detail = "NSE first listed this after its ex-date"
                result.reviews.append(
                    ActionReview(Reason.LISTED_LATE, symbol, instrument, ex_date, None, purpose, detail)
                )


def _undated_reviews(
    undated: dict[tuple[str, str, date | None], date],
    dated: dict[tuple[date, str], set[str]],
    listings: dict[str, list[HistoryRow]],
    result: ActionResult,
) -> None:
    """Notices that never got an ex-date; one that did later is already an action."""
    got_a_date = {(symbol, purpose, ex_date) for (ex_date, symbol), found in dated.items() for purpose in found}
    for (symbol, purpose, record), seen in sorted(undated.items(), key=lambda item: (item[1], item[0][:2])):
        reading = classify(purpose)
        last = record or date.max
        if not (reading.effects or reading.problem) or any(
            s == symbol and p == purpose and seen <= ex <= last for s, p, ex in got_a_date
        ):
            continue
        detail = f"NSE gave no ex-date; first listed {seen}, record date {record or 'not given'}"
        instrument = _instrument(listings[symbol], record or seen)
        result.reviews.append(ActionReview(Reason.NO_EX_DATE, symbol, instrument, None, record, purpose, detail))
