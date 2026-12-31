"""The owner's fixes to corporate actions (nse/action_fixes.toml), where NSE's files are wrong or silent.

Each entry gives a reason and the events it covers. An [[action]] event states what happened to
one share on one date, in place of whatever NSE's notices gave for that kind of action. A
[[no_action]] event says nothing (or nothing of one kind) happened to the price. Either settles
that day's reviews of the ticker, except one that names another kind of action.
The file holds decisions and published terms, not market data, so it lives in git. Anything
not exactly right is refused, and so is a [[no_action]] with nothing left to act on.
"""

import tomllib
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from importlib import resources
from typing import Any, Final

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.action_types import Action, ActionResult, ActionReview
from quant.lake.nse.identity import Tickers
from quant.lake.nse.purpose_words import BONUS_WORD, CONSOLIDATION, FACE_WORD, RIGHTS_WORD, Kind

FIXES_FILE: Final = "action_fixes.toml"
OWNER: Final = "owner"
ACTION, NO_ACTION = "action", "no_action"
ENTRY_KEYS: Final = frozenset({"reason", "events"})
NEEDED: Final = frozenset({"symbol", "ex_date"})
TRADED_ON: Final = "traded_on"  # a day the ticker did trade, when it was not trading around the ex-date
FACES: Final = frozenset({"face_before", "face_after"})
TERMS: Final[dict[Kind, frozenset[str]]] = {
    Kind.BONUS: frozenset({"new", "held"}),
    Kind.SPLIT: FACES,
    Kind.CONSOLIDATION: FACES,
    Kind.RIGHTS: frozenset({"new", "held", "issue_price"}),
    Kind.DIVIDEND: frozenset({"cash"}),
    Kind.DEMERGER: frozenset(),  # these three are measured by the market (lake/research.py)
    Kind.SCHEME: frozenset(),
    Kind.CAPITAL_REDUCTION: frozenset(),
}
MEASURED: Final = frozenset({Kind.DEMERGER, Kind.SCHEME, Kind.CAPITAL_REDUCTION})
# A fix of another kind does not settle a review that names one of these.
NAMED: Final = (
    (BONUS_WORD, frozenset({Kind.BONUS})),
    (RIGHTS_WORD, frozenset({Kind.RIGHTS})),
    (FACE_WORD, frozenset({Kind.SPLIT, Kind.CONSOLIDATION})),
    (CONSOLIDATION, frozenset({Kind.SPLIT, Kind.CONSOLIDATION})),
)
WHOLE_NUMBERS: Final = frozenset({"new", "held"})


@dataclass(frozen=True)
class ActionFix:
    symbol: str
    ex_date: date
    kind: Kind | None  # None: a [[no_action]] about every kind
    happened: bool
    traded_on: date
    reason: str
    terms: dict[str, Any] = field(default_factory=dict)
    where: str = field(default="", compare=False)


def _invalid(what: str) -> AppError:
    code = ErrorCode.LAKE_OVERRIDE_INVALID
    return AppError(code, f"{AppError(code).detail} ({FIXES_FILE}: {what})")


def _day(value: Any, where: str) -> date:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise _invalid(f"{where} must be a date like 2015-06-15, not {value!r}")
    return value


def _text(raw: dict[str, Any], key: str, where: str) -> str:
    value = raw[key]
    if not isinstance(value, str) or not value.strip():
        raise _invalid(f"{where}: {key} must be text")
    return value.strip()


def _terms(raw: dict[str, Any], names: frozenset[str], where: str) -> dict[str, Any]:
    for name in sorted(names):
        value = raw[name]
        allowed = int if name in WHOLE_NUMBERS else (int, float)
        if isinstance(value, bool) or not isinstance(value, allowed) or value <= 0:
            raise _invalid(f"{where}: {name} must be a number above zero, not {value!r}")
    return {name: raw[name] if name in WHOLE_NUMBERS else float(raw[name]) for name in names}


def _kind(raw: dict[str, Any], where: str, *, happened: bool) -> Kind | None:
    known = {kind.value: kind for kind in (TERMS if happened else Kind)}
    if not happened and "kind" not in raw:
        return None
    if raw.get("kind") not in known:
        raise _invalid(f"{where}: kind must be one of {', '.join(known)}, not {raw.get('kind')!r}")
    return known[raw["kind"]]


def _entry(raw: Any, section: str, number: int) -> list[ActionFix]:
    where = f"{section} {number}"
    if not isinstance(raw, dict) or set(raw) != ENTRY_KEYS:
        raise _invalid(f"{where} needs exactly a reason and events")
    reason, events = _text(raw, "reason", where), raw["events"]
    if not isinstance(events, list) or not events:
        raise _invalid(f"{where}: events must list at least one event")
    return [_fix(event, section, reason, f"{where}, event {n}") for n, event in enumerate(events, start=1)]


def _fix(raw: Any, section: str, reason: str, where: str) -> ActionFix:
    happened = section == ACTION
    if not isinstance(raw, dict):
        raise _invalid(f"{where} must be like {{ symbol = ..., ex_date = ... }}")
    kind = _kind(raw, where, happened=happened)
    terms = TERMS[kind] if happened and kind else frozenset[str]()
    if missing := sorted((NEEDED | terms) - set(raw)):
        raise _invalid(f"{where} needs {', '.join(missing)}")
    if extra := sorted(set(raw) - NEEDED - terms - {TRADED_ON, "kind"}):
        raise _invalid(f"{where} does not take {', '.join(extra)}")
    symbol, ex_date = _text(raw, "symbol", where), _day(raw["ex_date"], f"{where}: ex_date")
    return ActionFix(
        symbol=symbol,
        ex_date=ex_date,
        kind=kind,
        happened=happened,
        traded_on=_day(raw.get(TRADED_ON, ex_date), f"{where}: {TRADED_ON}"),
        reason=reason,
        terms=_terms(raw, terms, where),
        where=f"{where} ({symbol} {ex_date})",
    )


def parse_action_fixes(text: str) -> list[ActionFix]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        raise _invalid(f"not valid TOML ({err})") from err
    if unknown := sorted(set(data) - {ACTION, NO_ACTION}):
        raise _invalid(f"unknown section {', '.join(unknown)}; only [[{ACTION}]] and [[{NO_ACTION}]] are understood")
    fixes: list[ActionFix] = []
    for section in (ACTION, NO_ACTION):
        entries = data.get(section, [])
        if not isinstance(entries, list):
            raise _invalid(f"each entry is its own [[{section}]] table")
        fixes += [fix for number, raw in enumerate(entries, start=1) for fix in _entry(raw, section, number)]
    seen: set[tuple[str, date, Kind | None]] = set()
    for fix in fixes:
        key = (fix.symbol, fix.ex_date, fix.kind)
        if key in seen:
            raise _invalid(f"{fix.where} is there twice")
        seen.add(key)
    return fixes


def load_action_fixes() -> list[ActionFix]:
    """The fixes shipped with the code (src/quant/lake/nse/action_fixes.toml)."""
    try:
        text = resources.files(__package__).joinpath(FIXES_FILE).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise _invalid(f"cannot read it ({type(err).__name__}: {err})") from err
    return parse_action_fixes(text)


def apply_fixes(result: ActionResult, fixes: Sequence[ActionFix], tickers: Tickers) -> None:
    """Change `result` to what the owner's fixes say happened."""
    fixed: dict[tuple[str, date | None], set[Kind | None]] = defaultdict(set)
    for fix in fixes:
        fixed[(fix.symbol, fix.ex_date)].add(fix.kind)
    settled = [item for item in result.reviews if _settles(item, fixed.get(_day_of(item), set()))]
    result.reviews[:] = [item for item in result.reviews if item not in settled]
    days_settled = {_day_of(item) for item in settled}
    for fix in fixes:
        instrument = tickers.on(fix.symbol, fix.traded_on)
        if instrument is None:
            raise _invalid(f"{fix.where}: no single company traded as {fix.symbol} around {fix.traded_on}")
        before = len(result.actions)
        result.actions[:] = [
            item
            for item in result.actions
            if (item.instrument_id, item.ex_date) != (instrument, fix.ex_date) or fix.kind not in (None, item.kind)
        ]
        if fix.happened and fix.kind:
            result.actions.append(
                Action(instrument, fix.symbol, fix.ex_date, fix.kind, purpose=fix.reason, source=OWNER, **fix.terms)
            )
        elif len(result.actions) == before and (fix.symbol, fix.ex_date) not in days_settled:
            raise _invalid(f"{fix.where}: there is nothing to remove or settle; delete the event")


def _day_of(item: ActionReview) -> tuple[str, date | None]:
    return item.symbol, item.ex_date or item.record_date


def _settles(item: ActionReview, kinds: set[Kind | None]) -> bool:
    """Whether fixes of `kinds` answer the review: all it names by word, or an event measured by the market."""
    if not kinds or None in kinds or kinds & MEASURED:
        return bool(kinds)
    return all(kinds & answers for word, answers in NAMED if word.search(item.purpose))
