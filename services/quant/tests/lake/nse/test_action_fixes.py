"""The owner's fixes to corporate actions: reading the file, and applying it."""

from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.action_fixes import apply_fixes, load_action_fixes, parse_action_fixes
from quant.lake.nse.actions import ActionResult, build_actions
from quant.lake.nse.identity import HistoryRow, Tickers
from quant.lake.nse.notices import Notice
from quant.lake.nse.purpose_words import Kind

EX = date(2015, 3, 9)
HISTORY = [HistoryRow("IN-ALPHA", "ALPHATEST", None, date(2014, 1, 1), date(2015, 12, 31))]
EVENT = 'symbol = "ALPHATEST", ex_date = 2015-03-09, kind = "bonus", new = 1, held = 1'


def file(event: str = EVENT, *more: str, section: str = "action", reason: str = 'reason = "BSE gives 1:1"') -> str:
    events = ", ".join(f"{{ {item} }}" for item in (event, *more))
    return f"[[{section}]]\n{reason}\nevents = [{events}]\n"


def built(*purposes: str) -> ActionResult:
    return build_actions([Notice("ALPHATEST", "EQ", EX, None, EX, purpose) for purpose in purposes], HISTORY)


def fixed(text: str, *purposes: str) -> ActionResult:
    result = built(*purposes)
    apply_fixes(result, parse_action_fixes(text), Tickers(HISTORY))
    return result


def refused(text: str) -> str:
    with pytest.raises(AppError) as failure:
        fixed(text)
    assert failure.value.code is ErrorCode.LAKE_OVERRIDE_INVALID
    return failure.value.detail


def test_a_fix_adds_the_action_and_settles_its_review() -> None:
    result = fixed(file(), "AGM/DIV-RS 29.50/BONUS")
    (action,) = result.actions
    assert (action.instrument_id, action.ex_date, action.kind) == ("IN-ALPHA", EX, Kind.BONUS)
    assert (action.new, action.held, action.source, action.purpose) == (1, 1, "owner", "BSE gives 1:1")
    assert result.reviews == []


def test_a_fix_replaces_only_nse_s_action_of_its_kind() -> None:
    result = fixed(file(), "BONUS 5:1", "DIV - RS 2 PER SH")
    assert sorted((a.kind, a.new, a.cash) for a in result.actions) == [("bonus", 1, None), ("dividend", None, 2)]


def test_one_reason_can_cover_many_events() -> None:
    dividend = 'symbol = "ALPHATEST", ex_date = 2015-03-09, kind = "dividend", cash = 29.5'
    assert [action.kind for action in fixed(file(EVENT, dividend)).actions] == [Kind.BONUS, Kind.DIVIDEND]


def test_no_action_removes_one_that_did_not_happen_or_settles_a_review() -> None:
    one, any_kind = 'symbol = "ALPHATEST", ex_date = 2015-03-09, kind = "bonus"', EVENT.partition(", kind")[0]
    assert fixed(file(one, section="no_action"), "BONUS 5:1").actions == []
    assert fixed(file(any_kind, section="no_action"), "SCH OF AGMT-BONUS DEB 6:1").reviews == []


def test_no_action_without_a_kind_removes_everything_that_day() -> None:
    text = file(EVENT.partition(", kind")[0], section="no_action")
    result = fixed(text, "BONUS 1:1", "DIV - RS 2 PER SH", "RIGHTS 1:4")
    assert (result.actions, result.reviews) == ([], [])


def test_a_fix_leaves_the_review_of_another_kind_open() -> None:
    dividend = 'symbol = "ALPHATEST", ex_date = 2015-03-09, kind = "dividend", cash = 2.0'
    result = fixed(file(dividend), "BONUS 1.5:1", "DIVIDEND")
    assert [review.purpose for review in result.reviews] == ["BONUS 1.5:1"]
    assert fixed(file(EVENT, dividend), "BONUS 1.5:1", "DIVIDEND").reviews == []


@pytest.mark.parametrize("kind", ["scheme", "demerger", "capital_reduction"])
def test_events_measured_by_the_market_need_no_terms(kind: str) -> None:
    event = f'symbol = "ALPHATEST", ex_date = 2015-03-09, kind = "{kind}"'
    assert [action.kind for action in fixed(file(event), "SCH OF AGMT-BONUS DEB 6:1").actions] == [kind]


def test_a_ticker_that_did_not_trade_near_the_date_is_found_on_the_day_it_did() -> None:
    late = EVENT.replace("2015-03-09", "2016-03-09")
    assert "no single company" in refused(file(late))
    assert len(fixed(file(late + ", traded_on = 2015-12-31")).actions) == 1


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        (file(EVENT.replace(", held = 1", "")), "needs held"),
        (file(EVENT + ", cash = 2.0"), "does not take cash"),
        (file(EVENT.replace("bonus", "gift")), "gift"),
        (file(EVENT.replace("new = 1", 'new = "1"')), "new must be"),
        (file(EVENT.replace("new = 1", "new = 0")), "new must be"),
        (file(EVENT.replace("2015-03-09", '"9 March"')), "ex_date must be"),
        (file(EVENT.replace('"ALPHATEST"', '""')), "symbol must be"),
        (file(EVENT, EVENT), "twice"),
        (file(reason='reasons = "x"'), "reason"),
        (file(reason='reason = " "'), "reason"),
        ('[[action]]\nreason = "x"\nevents = []\n', "events"),
        ('[[action]]\nreason = "x"\nevents = [3]\n', "event 1"),
        (file(EVENT.partition(", kind")[0], section="no_action"), "nothing"),
        (file(section="actions"), "actions"),
        ("[action]\n", "[[action]]"),
        ("[[action", "TOML"),
    ],
)
def test_anything_not_exactly_right_is_refused(text: str, problem: str) -> None:
    assert problem in refused(text)


def test_the_shipped_file_reads() -> None:
    load_action_fixes()
