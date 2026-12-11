from datetime import date

import pyarrow as pa

from quant.lake.nse.checks import PRICE_CHECKS, big_moves
from quant.lake.nse.parse import PRICE_SCHEMA
from quant.lake.quality import apply_checks

DAY = date(2015, 3, 9)


def row(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "date": DAY,
        "symbol": "ALPHATEST",
        "series": "EQ",
        "isin": "INE000Z01011",
        "open": 100.0,
        "high": 110.0,
        "low": 95.0,
        "close": 105.0,
        "last": 105.0,
        "prev_close": 100.0,
        "volume": 1000,
        "turnover": 105000.0,
        "trades": 10,
        "source": "nse_cm",
    }
    return base | overrides


def check(*rows: dict[str, object]) -> dict[str, int]:
    return apply_checks(pa.Table.from_pylist(list(rows), schema=PRICE_SCHEMA), PRICE_CHECKS).failed_by_check


def test_a_sound_row_passes_every_check() -> None:
    assert sum(check(row()).values()) == 0


def test_the_same_symbol_and_series_twice_on_one_day_fails_both_rows() -> None:
    assert check(row(), row(close=106.0), row(series="BE"))["duplicate_row"] == 2


def test_a_missing_or_non_positive_close_fails() -> None:
    assert check(row(close=None), row(close=0.0), row())["close_missing_or_not_positive"] == 2


def test_another_price_that_is_present_must_be_positive_but_may_be_missing() -> None:
    assert check(row(open=0.0), row(open=None), row(low=-1.0))["price_not_positive"] == 2


def test_low_and_high_must_bracket_open_and_close_when_all_are_present() -> None:
    counts = check(row(low=106.0), row(high=104.0), row(open=None, low=96.0), row())
    assert counts["low_high_out_of_order"] == 2


def test_big_moves_are_listed_for_review_not_failed() -> None:
    table = pa.Table.from_pylist(
        [
            row(),
            row(symbol="JUMPTEST", close=130.0),
            row(symbol="DROPTEST", close=70.0),
            row(symbol="NEWTEST", prev_close=None),
        ],
        schema=PRICE_SCHEMA,
    )
    assert sorted(r["symbol"] for r in big_moves(table).to_pylist()) == ["DROPTEST", "JUMPTEST"]
