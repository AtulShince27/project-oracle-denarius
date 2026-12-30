"""One event listed on two dates: NSE moves actions, and sometimes gives two ex-dates for one record date.

Two actions of one instrument on the same terms within ACTION_MOVED_MAX_DAYS are one event, on
the later date, when NSE stopped listing the earlier one, when both have the same record date,
or when they change the number of shares (nobody splits twice in a month). Dividends do repeat,
so two alike within ACTION_REPEATED_MAX_DAYS that NSE listed to the end are both kept, and the
earlier one goes to review.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

from quant.lake.nse.action_types import Action, ActionResult, ActionReview, Reason
from quant.lake.nse.constants import ACTION_MOVED_MAX_DAYS, ACTION_REPEATED_MAX_DAYS
from quant.lake.nse.purpose_words import Kind


@dataclass(frozen=True)
class Found:
    """An action with what its notices said about its dates."""

    action: Action
    to_the_end: bool  # NSE still listed this kind of action on the ex-date itself
    records: frozenset[date]


def _terms(action: Action) -> Action:
    return replace(action, symbol="", ex_date=date.min, purpose="", possibly_cut=False)


def settle_repeats(found: Sequence[Found], result: ActionResult) -> None:
    """Add every action of `found` to `result` once, with a review for each one moved or repeated."""
    alike: dict[Action, list[Found]] = defaultdict(list)
    for item in found:
        alike[_terms(item.action)].append(item)
    for item in found:
        action = item.action
        limit = action.ex_date + timedelta(days=ACTION_MOVED_MAX_DAYS)
        later = [other for other in alike[_terms(action)] if action.ex_date < other.action.ex_date <= limit]
        if not later:
            result.actions.append(action)
            continue
        after = min(later, key=lambda other: other.action.ex_date)
        gone = not item.to_the_end or bool(item.records & after.records) or action.kind is not Kind.DIVIDEND
        if gone:
            result.reviews.append(_review(Reason.MOVED, action, f"moved to {after.action.ex_date}, where it counts"))
            continue
        result.actions.append(action)
        if (after.action.ex_date - action.ex_date).days <= ACTION_REPEATED_MAX_DAYS:
            detail = f"the same dividend again on {after.action.ex_date}; both are counted"
            result.reviews.append(_review(Reason.REPEATED, action, detail))


def _review(reason: Reason, action: Action, detail: str) -> ActionReview:
    return ActionReview(reason, action.symbol, action.instrument_id, action.ex_date, None, action.purpose, detail)
