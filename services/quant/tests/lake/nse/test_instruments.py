import random
from datetime import date, timedelta

import pytest

from quant.lake.nse.constants import NO_ISIN_MAX_GAP_SESSIONS
from quant.lake.nse.instruments import Listing, Rename, ReviewKind, link
from quant.lake.nse.listings import listings_from_prices
from quant.lake.nse.parse import parse_bhavcopy
from quant.lake.nse.urls import bhavcopy_file
from tests.lake.nse.fixtures import CM_2006_HEADER, CM_HEADER, zipped

# Trading sessions in these tests: the first three weekdays of two January weeks.
S = [date(2010, 1, d) for d in (4, 5, 6, 11, 12, 13)]
# About a year of weekdays from the same start, for rules measured in sessions.
LONG = [
    date(2010, 1, 4) + timedelta(days=i) for i in range(370) if (date(2010, 1, 4) + timedelta(days=i)).weekday() < 5
]


def listing(symbol: str, isin: str | None, first: int, last: int) -> Listing:
    return Listing(symbol, isin, S[first], S[last])


def ids(result_listings: list[tuple[str, str, str | None]]) -> set[str]:
    return {row[0] for row in result_listings}


def history(listings: list[Listing], renames: tuple[Rename, ...] = ()) -> list[tuple[str, str, str | None]]:
    result = link(listings, S, renames)
    return [(h.instrument_id, h.symbol, h.isin) for h in result.history]


def test_a_single_listing_is_one_instrument_named_after_its_isin() -> None:
    assert history([listing("ALPHA", "INE000Z01011", 0, 5)]) == [("IN-INE000Z01011", "ALPHA", "INE000Z01011")]


def test_a_rename_with_the_same_isin_is_one_instrument() -> None:
    rows = history([listing("OLDNAME", "INE000Z01011", 0, 2), listing("NEWNAME", "INE000Z01011", 3, 5)])
    assert ids(rows) == {"IN-INE000Z01011"}
    assert [r[1] for r in rows] == ["OLDNAME", "NEWNAME"]


def test_an_isin_change_on_the_next_session_is_one_instrument_named_after_the_first_isin() -> None:
    rows = history([listing("ALPHA", "INE000Z01011", 0, 2), listing("ALPHA", "INE000Z01029", 3, 5)])
    assert ids(rows) == {"IN-INE000Z01011"}


def test_the_no_isin_years_join_the_first_isin_on_the_next_session() -> None:
    rows = history([listing("ALPHA", None, 0, 2), listing("ALPHA", "INE000Z01011", 3, 5)])
    assert rows == [("IN-INE000Z01011", "ALPHA", None), ("IN-INE000Z01011", "ALPHA", "INE000Z01011")]


def test_a_stock_that_never_had_an_isin_is_named_after_its_symbol_and_first_day() -> None:
    assert history([listing("GONE", None, 1, 2)]) == [("IN-GONE-20100105", "GONE", None)]


def test_a_symbol_reused_after_a_gap_is_a_new_instrument_and_flagged() -> None:
    result = link([listing("REUSED", "INE000Z01011", 0, 1), listing("REUSED", "INE000Z09999", 4, 5)], S, ())
    assert {h.instrument_id for h in result.history} == {"IN-INE000Z01011", "IN-INE000Z09999"}
    assert [r.kind for r in result.reviews] == [ReviewKind.SYMBOL_REUSED_AFTER_GAP]
    assert "REUSED" in result.reviews[0].detail


def test_a_whole_chain_of_renames_and_isin_changes_is_one_instrument_in_date_order() -> None:
    chain = [
        listing("OLD", None, 0, 0),
        listing("OLD", "INE000Z01011", 1, 2),
        listing("NEW", "INE000Z01011", 3, 3),
        listing("NEW", "INE000Z01029", 4, 5),
    ]
    rows = history(chain)
    assert ids(rows) == {"IN-INE000Z01011"}
    assert [(r[1], r[2]) for r in rows] == [
        ("OLD", None),
        ("OLD", "INE000Z01011"),
        ("NEW", "INE000Z01011"),
        ("NEW", "INE000Z01029"),
    ]


def test_a_listed_symbol_change_links_the_no_isin_years() -> None:
    rows = history([listing("OLD", None, 0, 2), listing("NEW", None, 3, 5)], (Rename("OLD", "NEW", S[3]),))
    assert ids(rows) == {"IN-OLD-20100104"}


def test_a_listed_symbol_change_that_does_not_line_up_is_ignored_and_flagged() -> None:
    far = NO_ISIN_MAX_GAP_SESSIONS + 2
    result = link(
        [Listing("OLD", None, LONG[0], LONG[1]), Listing("NEW", None, LONG[far + 2], LONG[far + 5])],
        LONG,
        (Rename("OLD", "NEW", LONG[2]),),
    )
    assert len({h.instrument_id for h in result.history}) == 2
    assert [r.kind for r in result.reviews] == [ReviewKind.RENAME_NOT_MATCHED]
    assert "OLD last traded 2010-01-05" in result.reviews[0].detail


def test_two_symbols_trading_on_the_same_day_inside_one_instrument_are_flagged() -> None:
    result = link([listing("ONE", "INE000Z01011", 0, 3), listing("TWO", "INE000Z01011", 2, 5)], S, ())
    assert [r.kind for r in result.reviews] == [ReviewKind.OVERLAPPING_LISTINGS]


def test_the_result_does_not_depend_on_input_order() -> None:
    chain = [
        listing("OLD", None, 0, 0),
        listing("OLD", "INE000Z01011", 1, 2),
        listing("NEW", "INE000Z01011", 3, 3),
        listing("BETA", "INE000Z02019", 0, 5),
    ]
    expected = link(chain, S, ())
    shuffled = chain[:]
    random.Random(7).shuffle(shuffled)
    assert link(shuffled, S, ()) == expected


def test_instruments_summarise_each_id_with_its_first_and_last_day() -> None:
    result = link([listing("OLD", None, 0, 2), listing("OLD", "INE000Z01011", 3, 4)], S, ())
    assert [(i.instrument_id, i.first_date, i.last_date) for i in result.instruments] == [
        ("IN-INE000Z01011", S[0], S[4])
    ]


def test_listings_come_from_price_rows_whatever_the_series_and_null_isins_group_together() -> None:
    early = "ALPHATEST,EQ,1,1,1,1,1,1,1,1,{d},"
    later = "ALPHATEST,{s},1,1,1,1,1,1,1,1,{d},1,INE000Z01011,"
    days = [(date(2006, 1, 2), CM_2006_HEADER, early, "EQ"), (date(2006, 1, 3), CM_2006_HEADER, early, "EQ")]
    days += [(date(2015, 3, 9), CM_HEADER, later, "EQ"), (date(2015, 3, 10), CM_HEADER, later, "BE")]
    tables = [
        parse_bhavcopy(bhavcopy_file(d), zipped(header, row.format(d=f"{d:%d-%b-%Y}".upper(), s=series)))
        for d, header, row, series in days
    ]
    listings, sessions = listings_from_prices(tables)
    assert sorted(listings, key=lambda item: item.first) == [
        Listing("ALPHATEST", None, date(2006, 1, 2), date(2006, 1, 3)),
        Listing("ALPHATEST", "INE000Z01011", date(2015, 3, 9), date(2015, 3, 10)),
    ]
    assert sessions == [d for d, *_ in days]


def test_a_continuation_follows_the_listing_that_ended_last_not_a_shorter_overlapping_one() -> None:
    result = link(
        [
            listing("SHARED", "INE000Z01011", 0, 3),  # the main share
            listing("SHARED", "INE000Z01037", 1, 2),  # a short-lived security briefly on the same symbol
            listing("SHARED", "INE000Z01029", 4, 5),  # the main share's new ISIN, next session
        ],
        S,
        (),
    )
    by_isin = {h.isin: h.instrument_id for h in result.history}
    assert by_isin["INE000Z01029"] == by_isin["INE000Z01011"] == "IN-INE000Z01011"
    assert by_isin["INE000Z01037"] == "IN-INE000Z01037"
    assert [r.kind for r in result.reviews] == [ReviewKind.SYMBOL_OVERLAPS]


def test_a_change_dated_on_a_non_trading_day_counts_from_the_next_session() -> None:
    saturday = date(2010, 1, 9)  # between S[2] (Wed 6th) and S[3] (Mon 11th)
    rows = history([listing("OLD", None, 0, 2), listing("NEW", None, 3, 5)], (Rename("OLD", "NEW", saturday),))
    assert ids(rows) == {"IN-OLD-20100104"}


def test_two_listings_sharing_a_symbol_at_the_same_time_are_kept_apart_and_flagged() -> None:
    result = link([listing("TWIN", "INE000Z01011", 0, 2), listing("TWIN", "INE000Z01037", 1, 5)], S, ())
    assert len(result.instruments) == 2
    assert [r.kind for r in result.reviews] == [ReviewKind.SYMBOL_OVERLAPS]


def test_every_overlap_inside_an_instrument_is_reported_not_just_neighbours() -> None:
    members = [
        listing("X", "INE000Z01011", 0, 5),
        listing("Y", "INE000Z01011", 1, 1),
        listing("Z", "INE000Z01011", 3, 3),
    ]
    details = [r.detail for r in link(members, S, ()).reviews]
    assert any("X (INE000Z01011) and Y" in d for d in details)
    assert any("X (INE000Z01011) and Z" in d for d in details)


def test_symbol_changes_outside_the_sessions_are_counted_not_reviewed() -> None:
    renames = (Rename("OLD", "NEW", date(2001, 1, 1)), Rename("LATER", "LATEST", date(2030, 1, 1)))
    result = link([listing("ALPHA", "INE000Z01011", 0, 5)], S, renames)
    assert result.reviews == []
    assert result.renames_outside == 2


def test_listings_from_no_tables_is_empty() -> None:
    assert listings_from_prices([]) == ([], [])


def no_isin_tables(trading: dict[str, list[date]]) -> list:  # type: ignore[type-arg]
    by_day: dict[date, list[str]] = {}
    for symbol, days in trading.items():
        for d in days:
            by_day.setdefault(d, []).append(symbol)
    rows = "{s},EQ,1,1,1,1,1,1,1,1,{d},"
    return [
        parse_bhavcopy(
            bhavcopy_file(d),
            zipped(CM_2006_HEADER, *(rows.format(s=s, d=f"{d:%d-%b-%Y}".upper()) for s in sorted(symbols))),
        )
        for d, symbols in sorted(by_day.items())
    ]


def test_without_isins_a_long_absence_starts_a_new_listing() -> None:
    sessions = [
        date(2006, 1, 2) + timedelta(days=i) for i in range(400) if (date(2006, 1, 2) + timedelta(days=i)).weekday() < 5
    ]
    gap = NO_ISIN_MAX_GAP_SESSIONS + 1
    reused = sessions[:5] + sessions[5 + gap : 5 + gap + 5]
    quiet = sessions[:5] + sessions[5 + gap - 2 : 5 + gap + 3]  # absent exactly the limit: same listing
    listings, _ = listings_from_prices(no_isin_tables({"REUSED": reused, "QUIET": quiet, "DAILY": sessions[:40]}))
    spans = sorted((item.symbol, item.first, item.last) for item in listings)
    assert [s[0] for s in spans] == ["DAILY", "QUIET", "REUSED", "REUSED"]
    result = link(listings, sessions[:40], ())
    assert len({h.instrument_id for h in result.history if h.symbol == "REUSED"}) == 2
    assert ReviewKind.SYMBOL_REUSED_AFTER_GAP in {r.kind for r in result.reviews}


def test_a_ticker_taken_by_another_company_on_the_day_of_a_listed_change_is_not_joined() -> None:
    result = link(
        [
            listing("A", "INE000Z01011", 0, 2),  # company X as A
            listing("B", "INE000Z01011", 3, 5),  # company X renamed to B
            listing("A", "INE000Z07777", 3, 5),  # company Y takes A the same session
        ],
        S,
        (Rename("A", "B", S[3]),),
    )
    by_isin = {h.isin: h.instrument_id for h in result.history}
    assert by_isin["INE000Z07777"] != by_isin["INE000Z01011"]
    assert ReviewKind.SYMBOL_REUSED_AT_CHANGE in {r.kind for r in result.reviews}


def test_two_companies_swapping_tickers_on_one_day_stay_apart() -> None:
    result = link(
        [
            listing("A", None, 0, 2),
            listing("B", None, 0, 2),
            listing("A", None, 3, 5),
            listing("B", None, 3, 5),
        ],
        S,
        (Rename("A", "B", S[3]), Rename("B", "A", S[3])),
    )
    assert len(result.instruments) == 2
    history = {(h.symbol, h.valid_from): h.instrument_id for h in result.history}
    assert history[("A", S[0])] == history[("B", S[3])]
    assert history[("B", S[0])] == history[("A", S[3])]


def test_with_no_sessions_nothing_links_and_every_change_is_outside() -> None:
    result = link([], [], (Rename("A", "B", S[0]),))
    assert (result.history, result.instruments, result.reviews, result.renames_outside) == ([], [], [], 1)


def test_a_price_row_without_a_date_breaks_the_contract_loudly() -> None:
    import pyarrow as pa

    from quant.constants.errors import ErrorCode
    from quant.errors import AppError

    broken = pa.table({"date": pa.array([None], pa.date32()), "symbol": ["X"], "series": ["EQ"], "isin": [None]})
    with pytest.raises(AppError) as info:
        listings_from_prices([broken])
    assert info.value.code is ErrorCode.NSE_FORMAT_UNKNOWN


def test_a_rename_whose_tickers_never_traded_says_so() -> None:
    result = link([listing("OTHER", None, 0, 5)], S, (Rename("OLD", "NEW", S[3]),))
    assert "OLD never traded" in result.reviews[0].detail
    assert "NEW never traded" in result.reviews[0].detail


# Proposal A: the handover from no-ISIN rows to the first ISIN tolerates thin trading.


def test_the_first_isin_joins_its_no_isin_years_across_a_short_gap() -> None:
    result = link([listing("THIN", None, 0, 1), listing("THIN", "INE000Z01011", 3, 5)], S, ())
    assert {h.instrument_id for h in result.history} == {"IN-INE000Z01011"}
    assert result.reviews == []


def test_the_first_isin_after_a_long_absence_is_still_kept_apart() -> None:
    far = NO_ISIN_MAX_GAP_SESSIONS + 3  # LONG[2] .. LONG[far - 1]: one session more than the tolerance
    result = link(
        [Listing("THIN", None, LONG[0], LONG[1]), Listing("THIN", "INE000Z01011", LONG[far], LONG[far])], LONG, ()
    )
    assert len(result.instruments) == 2
    assert [r.kind for r in result.reviews] == [ReviewKind.SYMBOL_REUSED_AFTER_GAP]


def test_an_isin_change_to_another_issuer_after_a_gap_still_needs_the_next_session() -> None:
    result = link([listing("SPLIT", "INE000Z01011", 0, 1), listing("SPLIT", "INE999Y01029", 3, 5)], S, ())
    assert len(result.instruments) == 2
    assert [r.kind for r in result.reviews] == [ReviewKind.SYMBOL_REUSED_AFTER_GAP]


# Owner's decision 2026-12-13: a split or consolidation pauses trading for a few sessions and
# issues a new ISIN with the same issuer code (first 9 characters); that is one security.


def test_a_split_pause_with_the_same_issuer_code_is_one_instrument() -> None:
    result = link([listing("SPLIT", "INE483S01020", 0, 1), listing("SPLIT", "INE483S01038", 3, 5)], S, ())
    assert {h.instrument_id for h in result.history} == {"IN-INE483S01020"}
    assert result.reviews == []


def test_a_same_issuer_isin_after_a_long_suspension_is_still_kept_apart() -> None:
    far = NO_ISIN_MAX_GAP_SESSIONS + 3
    result = link(
        [Listing("SUSP", "INE891A01014", LONG[0], LONG[1]), Listing("SUSP", "INE891A01022", LONG[far], LONG[far])],
        LONG,
        (),
    )
    assert len(result.instruments) == 2
    assert [r.kind for r in result.reviews] == [ReviewKind.SYMBOL_REUSED_AFTER_GAP]


def test_a_new_security_type_from_the_same_issuer_is_not_a_split() -> None:
    result = link([listing("PART", "INE483S01020", 0, 1), listing("PART", "INE483S02010", 3, 5)], S, ())
    assert len(result.instruments) == 2


# Proposal B: only share series link by symbol; every other series is its own security.


def test_bonds_sharing_a_company_ticker_are_separate_and_not_flagged() -> None:
    result = link(
        [
            listing("CO", "INE000Z01011", 0, 5),
            Listing("CO", "INE000Z07011", S[1], S[5], series="N1"),
            Listing("CO", "INE000Z07029", S[1], S[5], series="N2"),
        ],
        S,
        (),
    )
    assert len(result.instruments) == 3
    assert result.reviews == []


def test_a_bond_without_an_isin_is_named_after_symbol_series_and_first_day() -> None:
    result = link([Listing("CO", None, S[1], S[2], series="N1"), Listing("CO", None, S[1], S[2], series="N2")], S, ())
    assert [i.instrument_id for i in result.instruments] == ["IN-CO-N1-20100105", "IN-CO-N2-20100105"]


def test_listings_keep_other_series_apart_and_ignore_share_series_changes() -> None:
    header, d1, d2 = CM_2006_HEADER, date(2006, 1, 2), date(2006, 1, 3)
    rows = "{s},{series},1,1,1,1,1,1,1,1,{d},"
    tables = [
        parse_bhavcopy(
            bhavcopy_file(d),
            zipped(header, *(rows.format(s="CO", series=x, d=f"{d:%d-%b-%Y}".upper()) for x in series)),
        )
        for d, series in ((d1, ["EQ", "N1", "N2"]), (d2, ["BE", "N1"]))
    ]
    listings, _ = listings_from_prices(tables)
    assert sorted((item.symbol, item.series or "", item.first, item.last) for item in listings) == [
        ("CO", "", d1, d2),
        ("CO", "N1", d1, d2),
        ("CO", "N2", d1, d1),
    ]


# Proposal C: a listed change matches within the tolerance, and already-linked pairs need no review.


def test_a_listed_change_matches_when_thin_trading_misses_the_exact_day() -> None:
    result = link(
        [listing("OLDNAME", None, 0, 1), listing("NEWNAME", None, 4, 5)], S, (Rename("OLDNAME", "NEWNAME", S[3]),)
    )
    assert len(result.instruments) == 1
    assert result.reviews == []


def test_a_listed_change_with_two_candidates_on_a_side_is_flagged() -> None:
    result = link(
        [listing("OLD", None, 0, 1), listing("OLD", None, 0, 2), listing("NEW", None, 3, 5)],
        S,
        (Rename("OLD", "NEW", S[3]),),
    )
    assert ReviewKind.RENAME_NOT_MATCHED in {r.kind for r in result.reviews}


def test_a_listed_change_already_linked_by_isin_needs_no_review() -> None:
    result = link(
        [
            listing("ISPAT", "INE000Z01011", 0, 2),
            listing("ISPAT", "INE000Z04011", 0, 2),
            listing("JSW", "INE000Z01011", 3, 5),
            listing("JSW", "INE000Z04011", 3, 5),
        ],
        S,
        (Rename("ISPAT", "JSW", S[3]),),
    )
    assert [r.kind for r in result.reviews].count(ReviewKind.RENAME_NOT_MATCHED) == 0


def test_an_old_ticker_still_trading_on_the_change_day_is_not_the_one_that_changed() -> None:
    result = link([listing("OLD", None, 0, 3), listing("NEW", None, 3, 5)], S, (Rename("OLD", "NEW", S[3]),))
    assert len(result.instruments) == 2
    assert ReviewKind.RENAME_NOT_MATCHED in {r.kind for r in result.reviews}


def test_a_listing_dated_outside_the_calendar_given_is_never_joined_on_a_guess() -> None:
    stray = date(2010, 1, 9)  # a Saturday: not in S
    result = link([Listing("ODD", None, S[0], stray), listing("ODD", "INE000Z01011", 3, 5)], S, ())
    assert len(result.instruments) == 2


def test_one_isin_trading_in_two_series_on_the_same_day_is_not_an_overlap() -> None:
    result = link(
        [listing("HDFC", "INE000Z01011", 0, 5), Listing("HDFC", "INE000Z01011", S[2], S[2], series="BL")],
        S,
        (),
    )
    assert len(result.instruments) == 1
    assert result.reviews == []


def test_different_isins_trading_on_the_same_day_inside_one_instrument_are_still_flagged() -> None:
    result = link([listing("KVB", "IN9000Z01011", 0, 3), listing("KVB", "INE000Z01011", 2, 5)], S, ())
    assert ReviewKind.SYMBOL_OVERLAPS in {r.kind for r in result.reviews}


def test_a_listed_change_counts_candidates_by_company_not_by_listing() -> None:
    # NEWNAME has a no-ISIN listing from the change day and an ISIN listing soon after; rule A
    # already makes them one company, so the change has exactly one candidate on each side.
    result = link(
        [listing("OLDNAME", None, 0, 2), listing("NEWNAME", None, 3, 3), listing("NEWNAME", "INE000Z01011", 4, 5)],
        S,
        (Rename("OLDNAME", "NEWNAME", S[3]),),
    )
    assert len(result.instruments) == 1
    assert result.reviews == []
