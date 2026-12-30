"""Adjusted prices: made-up companies whose right answers can be worked out by hand."""

from collections.abc import Iterator, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from quant.lake.nse.action_table import ACTION_SCHEMA
from quant.lake.nse.constants import ACTIONS_KEY
from quant.lake.nse.instrument_table import HISTORY_KEY, HISTORY_SCHEMA
from quant.lake.nse.parse import PRICE_SCHEMA
from quant.lake.research import create_views

D = [date(2015, 3, day) for day in (2, 3, 4, 5, 9, 10)]  # six sessions, a long weekend in the middle


class Lake:
    """Writes the three lake tables to a folder and opens the views over them."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.prices: list[dict[str, Any]] = []
        self.actions: list[dict[str, Any]] = []
        self.history: list[dict[str, Any]] = []

    def company(self, instrument: str, symbol: str, closes: Sequence[float | None], **more: Any) -> None:
        """A company on ticker `symbol` with these closes on D; None = did not trade."""
        self.listed(instrument, symbol, D[0], D[-1], series=more.pop("listed_series", None))
        for day, close in zip(D, closes, strict=False):
            if close is not None:
                self.trade(symbol, day, close, **more)

    def listed(self, instrument: str, symbol: str, first: date, last: date, series: str | None = None) -> None:
        self.history.append(
            dict(instrument_id=instrument, symbol=symbol, isin=None, valid_from=first, valid_to=last, series=series)
        )

    def trade(self, symbol: str, day: date, close: float, *, series: str = "EQ", volume: int = 100) -> None:
        prices = dict(open=close, high=close, low=close, close=close, last=close, prev_close=close)
        self.prices.append(dict(date=day, symbol=symbol, series=series, volume=volume, **prices))

    def action(self, kind: str, ex: date, *, instrument: str = "IN-A", **terms: Any) -> None:
        self.actions.append(dict(instrument_id=instrument, symbol="", ex_date=ex, kind=kind, **terms))

    def _write(self, key: str, rows: list[dict[str, Any]], schema: pa.Schema) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), path)

    def rows(self, instrument: str = "IN-A") -> list[dict[str, Any]]:
        self._write("clean/prices/market=IN/year=2015/part.parquet", self.prices, PRICE_SCHEMA)
        self._write(ACTIONS_KEY, self.actions, ACTION_SCHEMA)
        self._write(HISTORY_KEY, self.history, HISTORY_SCHEMA)
        with duckdb.connect() as con:
            create_views(con, lambda key: str(self.root / key))
            found = con.execute("SELECT * FROM in_prices WHERE instrument_id = ? ORDER BY date", [instrument])
            names = [column[0] for column in found.description or []]
            return [dict(zip(names, row, strict=True)) for row in found.fetchall()]


@pytest.fixture
def lake(tmp_path: Path) -> Iterator[Lake]:
    yield Lake(tmp_path)


def column(rows: list[dict[str, Any]], name: str) -> list[float]:
    return [pytest.approx(row[name], abs=1e-9) if row[name] is not None else None for row in rows]


def test_without_actions_adjusted_prices_are_the_prices(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 110, 99])
    rows = lake.rows()
    assert column(rows, "adj_close") == [100, 110, 99]
    assert column(rows, "ret") == [None, 0.1, -0.1]
    assert column(rows, "total_ret") == [None, 0.1, -0.1]


def test_a_split_scales_every_earlier_price_and_volume(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 100, 20, 22])
    lake.action("split", D[2], face_before=10.0, face_after=2.0)
    rows = lake.rows()
    assert column(rows, "adj_close") == [20, 20, 20, 22]
    assert column(rows, "adj_open") == [20, 20, 20, 22]
    assert column(rows, "adj_volume") == [500, 500, 100, 100]
    assert column(rows, "ret") == [None, 0, 0, 0.1]


@pytest.mark.parametrize(
    ("kind", "terms", "after"),
    [
        ("bonus", {"new": 1, "held": 1}, 50),
        ("bonus", {"new": 1, "held": 4}, 80),
        ("consolidation", {"face_before": 1.0, "face_after": 10.0}, 1000),
    ],
)
def test_bonus_and_consolidation_leave_no_move_of_their_own(
    lake: Lake, kind: str, terms: dict[str, Any], after: float
) -> None:
    lake.company("IN-A", "ALPHA", [100, after])
    lake.action(kind, D[1], **terms)
    assert column(lake.rows(), "ret") == [None, 0]


def test_rights_use_the_theoretical_ex_rights_price(lake: Lake) -> None:
    # 1 new for every 4 at 50, last close 100: (4 x 100 + 50) / 5 = 90
    lake.company("IN-A", "ALPHA", [100, 90])
    lake.action("rights", D[1], new=1, held=4, issue_price=50.0)
    rows = lake.rows()
    assert column(rows, "ret") == [None, 0]
    assert column(rows, "adj_close") == [90, 90]


@pytest.mark.parametrize("issue_price", [100.0, 120.0, None])
def test_rights_priced_at_or_above_the_market_or_unknown_change_nothing(lake: Lake, issue_price: float | None) -> None:
    lake.company("IN-A", "ALPHA", [100, 100])
    lake.action("rights", D[1], new=1, held=4, issue_price=issue_price)
    assert column(lake.rows(), "adj_close") == [100, 100]


def test_a_dividend_counts_only_in_the_total_return(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 95, 95])
    lake.action("dividend", D[1], cash=5.0)
    rows = lake.rows()
    assert column(rows, "ret") == [None, -0.05, 0]
    assert column(rows, "total_ret") == [None, 0, 0]
    assert column(rows, "adj_close") == [100, 95, 95]
    assert column(rows, "total_return_close") == [95, 95, 95]


def test_split_bonus_and_dividend_on_one_day_all_count(lake: Lake) -> None:
    # 100 pays 10, then a 10 to 5 split and a 1:1 bonus: 90 / 4 = 22.5
    lake.company("IN-A", "ALPHA", [100, 22.5])
    lake.action("split", D[1], face_before=10.0, face_after=5.0)
    lake.action("bonus", D[1], new=1, held=1)
    lake.action("dividend", D[1], cash=10.0)
    rows = lake.rows()
    assert column(rows, "adj_close") == [25, 22.5]
    assert column(rows, "total_ret") == [None, 0]


def test_actions_at_different_times_multiply(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 50, 50, 10])
    lake.action("bonus", D[1], new=1, held=1)
    lake.action("split", D[3], face_before=10.0, face_after=2.0)
    assert column(lake.rows(), "adj_close") == [10, 10, 10, 10]


def test_an_ex_date_without_a_trade_counts_at_the_next_trade(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, None, None, 50])
    lake.action("bonus", D[1], new=1, held=1)
    rows = lake.rows()
    assert column(rows, "ret") == [None, 0]
    assert column(rows, "adj_close") == [50, 50]


def test_an_action_before_the_first_or_after_the_last_trade_changes_nothing(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [None, 100, 100, None])
    lake.action("bonus", D[0], new=1, held=1)
    lake.action("bonus", D[4], new=1, held=1)
    assert column(lake.rows(), "adj_close") == [100, 100]


def test_a_later_action_never_changes_an_earlier_return(lake: Lake) -> None:
    """No look-ahead: returns known on a day stay the same when the future is added."""
    lake.company("IN-A", "ALPHA", [100, 110, 121, 60.5])
    before = column(lake.rows(), "total_ret")[:3]
    lake.action("bonus", D[3], new=1, held=1)
    lake.action("dividend", D[3], cash=2.0)
    assert column(lake.rows(), "total_ret")[:3] == before


def test_a_renamed_company_is_one_series(lake: Lake) -> None:
    lake.listed("IN-A", "OLDNAME", D[0], D[1])
    lake.listed("IN-A", "NEWNAME", D[2], D[-1])
    lake.trade("OLDNAME", D[1], 100)
    lake.trade("NEWNAME", D[2], 50)
    lake.action("split", D[2], face_before=2.0, face_after=1.0)
    rows = lake.rows()
    assert [row["symbol"] for row in rows] == ["OLDNAME", "NEWNAME"]
    assert column(rows, "ret") == [None, 0]


def test_another_company_s_actions_are_left_alone(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 100])
    lake.company("IN-B", "BETA", [100, 50])
    lake.action("bonus", D[1], instrument="IN-B", new=1, held=1)
    assert column(lake.rows("IN-A"), "adj_close") == [100, 100]
    assert column(lake.rows("IN-B"), "adj_close") == [50, 50]


def test_a_share_in_two_series_on_one_day_is_one_row_the_busier_one(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 101])
    lake.trade("ALPHA", D[1], 90, series="BE", volume=5)
    rows = lake.rows()
    assert column(rows, "close") == [100, 101]


def test_bonds_and_rights_entitlements_are_not_shares(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100])
    lake.trade("ALPHA", D[1], 9, series="N1")
    lake.company("IN-SM", "SMALLCO", [10, 11], series="SM", listed_series="SM")
    assert len(lake.rows()) == 1
    assert len(lake.rows("IN-SM")) == 2
