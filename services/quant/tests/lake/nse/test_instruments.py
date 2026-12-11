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
    result = link([listing("OLD", None, 0, 1), listing("NEW", None, 3, 5)], S, (Rename("OLD", "NEW", S[3]),))
    assert len({h.instrument_id for h in result.history}) == 2
    assert [r.kind for r in result.reviews] == [ReviewKind.RENAME_NOT_MATCHED]
    assert "OLD last traded 2010-01-05" in result.reviews[0].detail
    assert "NEW first traded 2010-01-11" in result.reviews[0].detail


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
    assert any("X and Y" in d for d in details)
    assert any("X and Z" in d for d in details)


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

    broken = pa.table({"date": pa.array([None], pa.date32()), "symbol": ["X"], "isin": [None]})
    with pytest.raises(AppError) as info:
        listings_from_prices([broken])
    assert info.value.code is ErrorCode.NSE_FORMAT_UNKNOWN


def test_a_rename_whose_tickers_never_traded_says_so() -> None:
    result = link([listing("OTHER", None, 0, 5)], S, (Rename("OLD", "NEW", S[3]),))
    assert "OLD never traded" in result.reviews[0].detail
    assert "NEW never traded" in result.reviews[0].detail
