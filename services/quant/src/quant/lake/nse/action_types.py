"""A corporate action, a notice for review, and why it is there."""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from quant.lake.nse.constants import ACTIONS_SOURCE
from quant.lake.nse.purpose_words import Kind


class Reason(StrEnum):
    UNCLEAR = "unclear"  # the purpose could not be read
    CONFLICT = "conflict"  # two notices for one day disagree
    NO_EX_DATE = "no_ex_date"
    MOVED = "moved"  # it counts on a later ex-date; nothing to do
    REPEATED = "repeated"  # the same dividend twice within days: one event or two?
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
