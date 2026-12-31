"""One event, one action: renames on the ex-date, moved and repeated notices, and undated share swaps."""

from datetime import date, timedelta

import pytest

from quant.lake.nse.actions import ActionResult, Reason, build_actions
from quant.lake.nse.identity import HistoryRow
from quant.lake.nse.notices import Notice
from quant.lake.nse.purpose_words import Kind

EX = date(2015, 3, 9)
FIRST, LAST = date(2014, 1, 1), date(2016, 12, 30)
ALPHA = HistoryRow("IN-ALPHA", "ALPHATEST", "INE000Z01011", FIRST, LAST)
SPLIT, MOVED_SPLIT = "FVSPLT FRM RS 10 TO RE 1", "FV SPLT FRM RS 10 TO RE 1"


def listed(purpose: str, ex: date = EX, *, record: date | None = None, symbol: str = "ALPHATEST") -> Notice:
    """Still listed on its ex-date."""
    return Notice(symbol, "EQ", ex, record, ex, purpose)


def dropped(purpose: str, ex: date = EX, *, symbol: str = "ALPHATEST") -> Notice:
    """Last listed in the file of the session before its ex-date."""
    return Notice(symbol, "EQ", ex, ex, ex - timedelta(days=1), purpose)


def undated(purpose: str, record: date | None, *, stood: bool = True) -> Notice:
    return Notice("ALPHATEST", "EQ", None, record, EX, purpose, stood=stood)


def build(*notices: Notice, history: tuple[HistoryRow, ...] = (ALPHA,)) -> ActionResult:
    return build_actions(notices, history)


def days(result: ActionResult) -> list[tuple[Kind, date]]:
    return [(action.kind, action.ex_date) for action in result.actions]


@pytest.mark.parametrize("purposes", [("BONUS 1:1", "BONUS 1:1"), ("DIV - RS 2 PER SH", "AGM/DIV-RS 2 PER SHARE")])
def test_a_company_renamed_on_its_ex_date_has_one_action(purposes: tuple[str, str]) -> None:
    history = (
        HistoryRow("IN-ALPHA", "OLDNAME", None, FIRST, EX - timedelta(days=1)),
        HistoryRow("IN-ALPHA", "NEWNAME", None, EX, LAST),
    )
    result = build(dropped(purposes[0], symbol="OLDNAME"), listed(purposes[1], symbol="NEWNAME"), history=history)
    assert [(action.symbol, action.new, action.cash) for action in result.actions] in (
        [("NEWNAME", 1, None)],
        [("NEWNAME", None, 2)],
    )


@pytest.mark.parametrize("still_listed", [(), (listed("ANNUAL GENERAL MEETING"),), (listed("DIV - RS 2 PER SH"),)])
def test_a_split_moved_to_a_later_date_counts_once_on_that_date(still_listed: tuple[Notice, ...]) -> None:
    later = EX + timedelta(days=10)
    result = build(dropped(SPLIT), listed(MOVED_SPLIT, later), *still_listed)
    assert [day for kind, day in days(result) if kind is Kind.SPLIT] == [later]
    (review,) = result.reviews
    assert (review.reason, review.ex_date) == (Reason.MOVED, EX)
    assert str(later) in review.detail


def test_two_ex_dates_for_one_record_date_are_one_action() -> None:
    record, later = EX + timedelta(days=1), EX + timedelta(days=1)
    result = build(listed("DIV - RS 2 PER SH", record=record), listed("DIV - RS 2 PER SH", later, record=record))
    assert days(result) == [(Kind.DIVIDEND, later)]


def test_the_same_dividend_twice_in_a_week_is_kept_and_reviewed() -> None:
    later = EX + timedelta(days=4)
    result = build(listed("DIV - RS 2 PER SH", record=EX), listed("DIV - RS 2 PER SH", later, record=later))
    assert len(result.actions) == 2
    assert [(review.reason, review.ex_date) for review in result.reviews] == [(Reason.REPEATED, EX)]


@pytest.mark.parametrize("gap", [10, 90])
def test_the_same_dividend_later_is_another_dividend(gap: int) -> None:
    later = EX + timedelta(days=gap)
    result = build(listed("DIV - RS 2 PER SH"), listed("DIV - RS 2 PER SH", later))
    assert (len(result.actions), result.reviews) == (2, [])


def test_a_dropped_dividend_and_the_same_one_months_later_are_two() -> None:
    assert len(build(dropped("DIV - RS 2 PER SH"), listed("DIV - RS 2 PER SH", EX + timedelta(days=90))).actions) == 2


@pytest.mark.parametrize(
    ("purpose", "kind"),
    [("CNSLDATNRE1 TO RS10", Kind.CONSOLIDATION), ("CAPITAL REDUCTION", Kind.CAPITAL_REDUCTION)],
)
def test_old_shares_that_stop_trading_change_on_their_record_date(purpose: str, kind: Kind) -> None:
    record = date(2015, 3, 12)
    result = build(undated(purpose, record))
    assert days(result) == [(kind, record)]
    assert result.reviews == []


@pytest.mark.parametrize(("record", "stood"), [(None, True), (date(2015, 3, 12), False)])
def test_a_swap_without_a_record_date_or_withdrawn_before_it_is_for_review(record: date | None, stood: bool) -> None:
    result = build(undated("CNSLDATNRE1 TO RS10", record, stood=stood))
    assert result.actions == []
    assert [review.reason for review in result.reviews] == [Reason.NO_EX_DATE]


def test_a_swap_worded_twice_postponed_or_dated_after_all_counts_once() -> None:
    record, later = date(2015, 3, 12), date(2015, 3, 24)
    one, two = "CONSOLIDATION RE1 TO RS10", "CNSLDATNRE1 TO RS10"
    assert days(build(undated(one, record), undated(two, record))) == [(Kind.CONSOLIDATION, record)]
    assert days(build(undated(one, record), undated(one, later))) == [(Kind.CONSOLIDATION, later)]
    assert days(build(undated(one, record), listed(two, later))) == [(Kind.CONSOLIDATION, later)]
