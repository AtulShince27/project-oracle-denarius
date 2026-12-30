"""Read NSE's free-text corporate-action purposes ("DIV-FIN RS.13+SPL RS.7.50", "BON 1:1/FV SPL RS.10TORE.1").

NSE has no fixed wording: 34,983 purposes from 2010 to 2026 use about 1,300 styles (census of the
stored PR files, 2026-12-30). The reader takes out one action at a time, most specific first:
bonus, rights, face-value change, then named events, and last the dividend, whose amounts are
whatever numbers are left. Anything it cannot read completely has no effects and a `problem` that
says why, so it goes to review. It never guesses.
"""

import re
from dataclasses import dataclass, field

from quant.lake.nse import purpose_words as words
from quant.lake.nse.purpose_words import CUT, PURPOSE_MAX_LENGTH, RE_MAX, Kind


@dataclass(frozen=True)
class Effect:
    kind: Kind
    cash: float | None = None  # dividend, rupees a share, every amount of that day added up
    new: int | None = None  # bonus and rights: `new` shares...
    held: int | None = None  # ...for every `held`
    face_before: float | None = None
    face_after: float | None = None
    premium: float | None = None  # rights: rupees above face value


@dataclass(frozen=True)
class Reading:
    effects: list[Effect] = field(default_factory=list)
    problem: str | None = None
    possibly_cut: bool = False  # the text fills NSE's field and ends in a number: digits may be missing
    dividends: frozenset[str] = frozenset()  # which dividends it names, with or without an amount


NO_AMOUNT = "a dividend without an amount"


class _UnclearError(Exception):
    """The purpose cannot be read completely; the message says what is missing."""


def classify(purpose: str) -> Reading:
    """Every price effect in `purpose`, or none and a problem for review."""
    text = _tidy(purpose)
    effects: list[Effect] = []
    try:
        if (words.BONUS_WORD.search(text) or words.RIGHTS_WORD.search(text)) and words.OTHER_SECURITY.search(text):
            raise _UnclearError("bonus or rights in another security, such as debentures")
        for step in (_take_bonus, _take_rights, _take_face_change):
            text, found = step(text)
            effects += found
        effects += _named_and_cash(text)
        _check_words(text, effects)
    except _UnclearError as err:
        return Reading(problem=str(err), dividends=_dividend_names(text))
    cut = bool(effects) and len(purpose.strip()) >= PURPOSE_MAX_LENGTH and purpose.rstrip()[-1:].isdigit()
    return Reading(effects, possibly_cut=cut, dividends=_dividend_names(text))


def _tidy(purpose: str) -> str:
    """Upper case, single spaces, and no dot after Rs or Re, so "RS.1.50" is one amount."""
    text = re.sub(r"\s+", " ", purpose.upper()).strip()
    return re.sub(r"(RS|RE)\.\s*(?=\d)", r"\1 ", text)


def _named_and_cash(text: str) -> list[Effect]:
    """What is left after ratios and face values: one event named by a word, and the dividend."""
    effects = [Effect(kind) for kind, pattern in words.NAMED if pattern.search(text)][:1]
    if words.DIVIDEND.search(text):
        effects.append(Effect(Kind.DIVIDEND, cash=_cash(text)))
    elif re.search(r"\d", text):
        raise _UnclearError("a number whose meaning is not clear")
    return effects


def _check_words(text: str, effects: list[Effect]) -> None:
    """Nothing may be left unexplained: an unknown word could be a misspelt action."""
    found = words.WORD.findall(text)
    unknown = [word for word in found if word not in (words.EFFECT_WORDS if effects else words.NOTICE_WORDS)]
    if unknown or not (found or effects):
        raise _UnclearError(f"wording not recognised: {' '.join(unknown) or 'no text'}")
    if effects and words.CANCELLED.search(text):
        raise _UnclearError("an action marked as cancelled, withdrawn or postponed")


def _dividend_names(text: str) -> frozenset[str]:
    """Which dividends are named: interim, special, or final (also when nothing says which)."""
    if not words.DIVIDEND.search(text):
        return frozenset()
    named = {name for name, pattern in words.DIVIDEND_NAMES if pattern.search(text)}
    amounts = re.findall(words.NUMBER, words.ORDINAL.sub("", text))
    return frozenset(named | ({"final"} if not named or len(amounts) > len(named) else set()))


def _take_bonus(text: str) -> tuple[str, list[Effect]]:
    if not words.BONUS_WORD.search(text):
        return text, []
    match = words.BONUS.search(text)
    if not match:
        raise _UnclearError("a bonus without a whole-number ratio")
    return _without(text, match), [Effect(Kind.BONUS, new=int(match[1]), held=int(match[2]))]


def _take_rights(text: str) -> tuple[str, list[Effect]]:
    if not words.RIGHTS_WORD.search(text):
        return text, []
    match = words.RIGHTS.search(text)
    if not match:
        raise _UnclearError("rights without a ratio and a price")
    premium = 0.0 if match[3] else float(match[4])
    return _without(text, match), [Effect(Kind.RIGHTS, new=int(match[1]), held=int(match[2]), premium=premium)]


def _take_face_change(text: str) -> tuple[str, list[Effect]]:
    consolidation = words.CONSOLIDATION.search(text) is not None
    match = words.FACE_CHANGE.search(text)
    if not match:
        if consolidation or words.FACE_WORD.search(text):
            raise _UnclearError("a face value change without both face values")
        return text, []
    before, after = float(match[1]), float(match[2])
    kind = Kind.CONSOLIDATION if consolidation else Kind.SPLIT
    if (after > before) is not consolidation or before == after or words.CAPITAL_REDUCTION.search(match[0]):
        raise _UnclearError(f"a face value change from {before:g} to {after:g} that does not fit its wording")
    return _without(text, match), [Effect(kind, face_before=before, face_after=after)]


def _cash(text: str) -> float:
    if words.NOT_RUPEES.search(text):
        raise _UnclearError("a number whose meaning is not clear beside a dividend")
    if any(float(amount) >= RE_MAX for amount in words.RE_AMOUNT.findall(text)):
        raise _UnclearError("a dividend in Re (one rupee) with a larger amount")
    amounts = [float(amount) for amount in re.findall(words.NUMBER, words.ORDINAL.sub("", text))]
    if not amounts:
        raise _UnclearError(NO_AMOUNT)
    if len(amounts) == 1 and words.SECOND_DIVIDEND.search(text):
        raise _UnclearError("a second dividend without its amount")
    return round(sum(amounts), 4)


def _without(text: str, match: re.Match[str]) -> str:
    return f"{text[: match.start()]} {CUT} {text[match.end() :]}"
