"""From notices to one row per action: linking to instruments, merging a day's notices, and reviews."""

from datetime import date, timedelta

import pytest

from quant.lake.nse.actions import Action, ActionReview, Reason, build_actions
from quant.lake.nse.identity import HistoryRow
from quant.lake.nse.notices import Notice
from quant.lake.nse.purpose_words import Kind

EX = date(2015, 3, 9)
FIRST, LAST = date(2014, 1, 1), date(2016, 12, 30)
ALPHA = HistoryRow("IN-ALPHA", "ALPHATEST", "INE000Z01011", FIRST, LAST)


def notice(purpose: str, *, symbol: str = "ALPHATEST", series: str = "EQ", ex: date | None = EX) -> Notice:
    return Notice(symbol, series, ex, None, ex or date(2015, 3, 2), purpose)


def build(*purposes: str) -> tuple[list[Action], list[ActionReview]]:
    result = build_actions([notice(p) for p in purposes], [ALPHA])
    return result.actions, result.reviews


def cash(*purposes: str) -> float | None:
    actions, reviews = build(*purposes)
    assert reviews == []
    assert [a.kind for a in actions] == [Kind.DIVIDEND]
    return actions[0].cash


def test_an_action_carries_its_instrument_dates_terms_and_source() -> None:
    actions, reviews = build("BONUS 1:2")
    assert reviews == []
    assert actions == [
        Action("IN-ALPHA", "ALPHATEST", EX, Kind.BONUS, new=1, held=2, purpose="BONUS 1:2", source="nse_pr")
    ]


def test_the_same_notice_in_two_series_is_one_action() -> None:
    result = build_actions([notice("BONUS 1:2"), notice("BONUS 1:2", series="BE")], [ALPHA])
    assert len(result.actions) == 1


def test_meetings_leave_no_row_and_no_review() -> None:
    assert build("ANNUAL GENERAL MEETING") == ([], [])


def test_a_final_and_an_interim_dividend_on_one_day_add_up() -> None:
    assert cash("AGM/DIV - RS 65 PER SH", "INTDIV - RS 25 PER SH") == 90
    assert cash("DIV- RS 2 PER SH", "INT DIV- RS 2 PER SH") == 4
    assert cash("SPL DIV - RS 110 PER SH", "INT DIV - RS 41 PER SH") == 151


def test_the_same_dividend_worded_twice_counts_once() -> None:
    assert cash("AGM/DIV-RE 0.50 PER SHARE", "DIVIDEND-RE 0.5 PER SHARE") == 0.5


def test_a_dividend_without_an_amount_gives_way_to_the_notice_that_has_it() -> None:
    assert cash("INTERIM DIVIDEND", "INT DIV-RS 5/- PER SHARE") == 5


def test_one_dividend_with_two_amounts_is_for_review() -> None:
    actions, (review,) = build("AGM/DIV RS 0.50 PER SHARE", "AGM/DIV RS 0.05 PER SHARE", "BONUS 1:1")
    assert [a.kind for a in actions] == [Kind.BONUS]  # what is clear still counts
    assert (review.reason, review.symbol, review.ex_date) == (Reason.CONFLICT, "ALPHATEST", EX)
    assert "0.05" in review.purpose and "0.50" in review.purpose


@pytest.mark.parametrize("other", ["INTERIM DIVIDEND", "SPECIAL DIVIDEND"])
def test_a_different_dividend_without_an_amount_is_not_lost(other: str) -> None:
    actions, (review,) = build("AGM/DIV-RS 5 PER SHARE", other)
    assert [a.cash for a in actions] == [5]
    assert (review.reason, review.purpose) == (Reason.UNCLEAR, other)


def test_a_combined_dividend_and_one_of_its_parts_are_not_counted_twice() -> None:
    actions, (review,) = build("DIV-FIN RS 2+SPL RS 3", "AGM/DIV-RS 2 PER SHARE")
    assert actions == []
    assert review.reason is Reason.CONFLICT


def test_a_notice_first_listed_after_its_ex_date_is_for_review() -> None:
    late = Notice("ALPHATEST", "EQ", EX, None, date(2015, 3, 11), "BONUS 7:1")
    result = build_actions([late], [ALPHA])
    assert result.actions == []
    assert [(r.reason, r.ex_date) for r in result.reviews] == [(Reason.LISTED_LATE, EX)]


def test_two_different_bonus_ratios_on_one_day_are_for_review() -> None:
    actions, (review,) = build("BONUS 1:1", "BONUS 1:2")
    assert actions == []
    assert review.reason is Reason.CONFLICT


def test_an_unclear_purpose_is_for_review_with_the_reason() -> None:
    actions, (review,) = build("BONUS 1.5:1")
    assert actions == []
    assert (review.reason, review.instrument_id) == (Reason.UNCLEAR, "IN-ALPHA")
    assert "ratio" in review.detail


def test_a_possibly_cut_amount_is_marked() -> None:
    actions, _ = build("AGM/DIV/SPDV-RS 12.50 & 1")
    assert actions[0].possibly_cut


def test_a_symbol_links_to_the_instrument_that_held_it_that_day() -> None:
    rows = [
        HistoryRow("IN-OLD", "ALPHATEST", None, FIRST, date(2015, 1, 30)),
        HistoryRow("IN-NEW", "ALPHATEST", "INE000Z01011", date(2015, 3, 9), LAST),
        HistoryRow("IN-BOND", "ALPHATEST", "INE000Z07022", FIRST, LAST, series="N1"),
    ]
    assert build_actions([notice("BONUS 1:1")], rows).actions[0].instrument_id == "IN-NEW"


@pytest.mark.parametrize(
    ("rows", "linked"),
    [
        # Not traded on the ex-date, between a split's old and new ISIN: both sides are the same company.
        ([("IN-A", FIRST, date(2015, 3, 5)), ("IN-A", date(2015, 3, 11), LAST)], "IN-A"),
        ([("IN-A", FIRST, date(2015, 3, 5))], "IN-A"),  # the last trade was days before
        ([("IN-A", FIRST, date(2015, 3, 5)), ("IN-B", date(2015, 3, 11), LAST)], None),  # which one?
        ([("IN-A", FIRST, date(2014, 6, 30))], None),  # gone for months
        ([], None),
    ],
)
def test_a_day_without_a_trade_links_only_when_there_is_one_answer(
    rows: list[tuple[str, date, date]], linked: str | None
) -> None:
    history = [HistoryRow(i, "ALPHATEST", None, a, b) for i, a, b in rows]
    result = build_actions([notice("BONUS 1:1")], history)
    assert [a.instrument_id for a in result.actions] == ([linked] if linked else [])
    assert [r.reason for r in result.reviews] == ([] if linked else [Reason.NOT_LINKED])


def test_an_action_without_an_ex_date_is_for_review_once() -> None:
    undated = [notice("CONSOLIDATION RE1 TO RS10", ex=None), notice("CONSOLIDATION RE1 TO RS10", ex=None, series="BE")]
    result = build_actions([*undated, notice("BOOK CLOSURE CANCELLED", ex=None)], [ALPHA])
    assert result.actions == []
    assert [(r.reason, r.ex_date) for r in result.reviews] == [(Reason.NO_EX_DATE, None)]


def test_a_notice_that_got_its_ex_date_later_needs_no_review() -> None:
    first = Notice("ALPHATEST", "EQ", None, date(2015, 3, 10), date(2015, 3, 2), "INTDIV - RS 3 PER SH")
    result = build_actions([first, notice("INTDIV - RS 3 PER SH")], [ALPHA])
    assert result.reviews == []
    assert len(result.actions) == 1


def test_rows_come_out_in_date_order_whatever_the_input_order() -> None:
    later = date(2015, 6, 1)
    notices = [notice("BONUS 1:1", ex=later), notice("DIV - RS 2 PER SH")]
    assert [a.ex_date for a in build_actions(notices, [ALPHA]).actions] == [EX, later]


def early(purpose: str, ex: date) -> Notice:
    """Last listed in the file of the session before its ex-date."""
    return Notice("ALPHATEST", "EQ", ex, ex, ex - timedelta(days=1), purpose)


def test_an_action_moved_to_a_later_date_counts_once_on_that_date() -> None:
    later = EX + timedelta(days=10)
    result = build_actions(
        [early("FVSPLT FRM RS 10 TO RE 1", EX), notice("FV SPLT FRM RS 10 TO RE 1", ex=later)], [ALPHA]
    )
    assert [(a.kind, a.ex_date) for a in result.actions] == [(Kind.SPLIT, later)]
    (review,) = result.reviews
    assert (review.reason, review.ex_date) == (Reason.MOVED, EX)
    assert str(later) in review.detail


def test_the_same_terms_much_later_or_listed_to_the_end_are_two_actions() -> None:
    far = EX + timedelta(days=90)
    assert (
        len(build_actions([early("DIV - RS 2 PER SH", EX), notice("DIV - RS 2 PER SH", ex=far)], [ALPHA]).actions) == 2
    )
    soon = EX + timedelta(days=10)
    both = [notice("DIV - RS 2 PER SH"), notice("DIV - RS 2 PER SH", ex=soon)]
    assert len(build_actions(both, [ALPHA]).actions) == 2


@pytest.mark.parametrize(
    ("purpose", "kind"),
    [("CNSLDATNRE1 TO RS10", Kind.CONSOLIDATION), ("CAPITAL REDUCTION", Kind.CAPITAL_REDUCTION)],
)
def test_old_shares_that_stop_trading_change_on_their_record_date(purpose: str, kind: Kind) -> None:
    record = date(2015, 3, 12)
    result = build_actions([Notice("ALPHATEST", "EQ", None, record, EX, purpose)], [ALPHA])
    assert [(a.kind, a.ex_date) for a in result.actions] == [(kind, record)]
    assert result.reviews == []


def test_without_a_record_date_either_it_is_for_review() -> None:
    result = build_actions([Notice("ALPHATEST", "EQ", None, None, EX, "CNSLDATNRE1 TO RS10")], [ALPHA])
    assert result.actions == []
    assert [review.reason for review in result.reviews] == [Reason.NO_EX_DATE]
