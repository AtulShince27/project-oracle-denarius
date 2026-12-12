"""Linking edge cases: the no-ISIN years, same-day takeovers, empty inputs and broken contracts."""

from datetime import date, timedelta

import pytest

from quant.lake.nse.constants import NO_ISIN_MAX_GAP_SESSIONS
from quant.lake.nse.instruments import Rename, ReviewKind, link
from quant.lake.nse.listings import listings_from_prices
from quant.lake.nse.parse import parse_bhavcopy
from quant.lake.nse.urls import bhavcopy_file
from tests.lake.nse.fixtures import CM_2006_HEADER, zipped
from tests.lake.nse.test_instruments import S, listing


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
