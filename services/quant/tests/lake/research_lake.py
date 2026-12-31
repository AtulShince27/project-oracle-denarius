"""A made-up lake of a few companies on six days, and the adjusted prices the views make of it."""

import io
from collections.abc import Sequence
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
from quant.lake.research import Jump, create_views, unexplained_jumps

D = [date(2015, 3, day) for day in (2, 3, 4, 5, 9, 10)]  # six sessions, a long weekend in the middle


def parquet(rows: Sequence[dict[str, Any]], schema: pa.Schema) -> bytes:
    """`rows` as the bytes of one Parquet file; columns a row leaves out are empty."""
    buffer = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(list(rows), schema=schema), buffer)
    return buffer.getvalue()


class Lake:
    """Writes the three lake tables to a folder and opens the views over them."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.prices: list[dict[str, Any]] = []
        self.actions: list[dict[str, Any]] = []
        self.history: list[dict[str, Any]] = []
        self.jumps: list[Jump] = []

    def company(self, instrument: str, symbol: str, closes: Sequence[float | None], **more: Any) -> None:
        """A company on ticker `symbol` with these closes on D; None = did not trade."""
        self.listed(instrument, symbol, D[0], D[-1], series=more.pop("listed_series", None))
        for day, close in zip(D, closes, strict=False):
            if close is not None:
                self.trade(symbol, day, close, **more)

    def listed(
        self,
        instrument: str,
        symbol: str,
        first: date,
        last: date,
        *,
        series: str | None = None,
        isin: str | None = None,
    ) -> None:
        self.history.append(
            dict(instrument_id=instrument, symbol=symbol, isin=isin, valid_from=first, valid_to=last, series=series)
        )

    def trade(
        self,
        symbol: str,
        day: date,
        close: float,
        *,
        series: str = "EQ",
        volume: int = 100,
        first: float | None = None,
        isin: str | None = None,
    ) -> None:
        """One day's trading; `first` is the opening price when it differs from the close."""
        prices = dict(open=first or close, high=close, low=close, close=close, last=close, prev_close=close)
        self.prices.append(dict(date=day, symbol=symbol, series=series, isin=isin, volume=volume, **prices))

    def action(self, kind: str, ex: date, *, instrument: str = "IN-A", **terms: Any) -> None:
        self.actions.append(dict(instrument_id=instrument, symbol="", ex_date=ex, kind=kind, **terms))

    def _write(self, key: str, rows: list[dict[str, Any]], schema: pa.Schema) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(parquet(rows, schema))

    def save(self) -> None:
        self._write("clean/prices/market=IN/year=2015/part.parquet", self.prices, PRICE_SCHEMA)
        self._write(ACTIONS_KEY, self.actions, ACTION_SCHEMA)
        self._write(HISTORY_KEY, self.history, HISTORY_SCHEMA)

    def rows(self, instrument: str = "IN-A") -> list[dict[str, Any]]:
        self.save()
        with duckdb.connect() as con:
            create_views(con, lambda key: str(self.root / key))
            found = con.execute("SELECT * FROM in_prices WHERE instrument_id = ? ORDER BY date", [instrument])
            names = [column[0] for column in found.description or []]
            rows = [dict(zip(names, row, strict=True)) for row in found.fetchall()]
            self.jumps = unexplained_jumps(con)
            return rows


def column(rows: list[dict[str, Any]], name: str) -> list[float]:
    return [pytest.approx(row[name], abs=1e-9) if row[name] is not None else None for row in rows]
