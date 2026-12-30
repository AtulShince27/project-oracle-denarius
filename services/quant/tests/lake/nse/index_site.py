"""A stand-in for NSE Indices' data service: made-up, steadily rising Nifty 50 values.

Real index values never go into git (rule 9). Days follow the lake's calendar plus Muhurat days,
as the real service does.
"""

import json
from collections.abc import Callable
from datetime import date, timedelta

from quant.lake.calendars import sessions_between
from quant.lake.constants import MUHURAT_SESSIONS, Market
from quant.lake.nse.index_series import Series

START = date(2006, 1, 2)
Row = dict[str, str]


def level(day: date) -> float:
    return 1000 + (day - START).days * 0.5


def price_row(day: date) -> Row:
    close = level(day)
    return {
        "RequestNumber": "His1",
        "Index Name": "",
        "INDEX_NAME": "Nifty 50",
        "HistoricalDate": f"{day:%d %b %Y}",
        "OPEN": f"{close - 1:.2f}",
        "HIGH": f"{close + 2:.2f}",
        "LOW": f"{close - 2:.2f}",
        "CLOSE": f"{close:.2f}",
    }


def total_return_row(day: date) -> Row:
    value = level(day) * (1 + (day - START).days * 0.00004)  # pulls ahead of the price, as dividends do
    return {
        "RequestNumber": "TRI1",
        "Index Name": "NIFTY 50",
        "Date": f"{day:%d %b %Y}",
        "TotalReturnsIndex": f"{value:.2f}",
        "NTR_Value": f"{value * 0.99:.2f}",
    }


MAKE = {Series.PRICE: price_row, Series.TOTAL_RETURN: total_return_row}


class IndexSite:
    """Answers any date range; `drop` hides days per series, `edit` changes a series' rows."""

    def __init__(
        self,
        *,
        drop: dict[Series, set[date]] | None = None,
        edit: dict[Series, Callable[[list[Row]], list[Row]]] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.drop = drop or {}
        self.edit = edit or {}
        self.error = error
        self.asked: list[tuple[Series, date, date]] = []

    def __call__(self, series: Series, first: date, last: date) -> bytes:
        self.asked.append((series, first, last))
        if self.error:
            raise self.error
        muhurat = {d for d in MUHURAT_SESSIONS[Market.INDIA] if first <= d <= last}
        days = sorted(({*sessions_between(Market.INDIA, first, last)} | muhurat) - self.drop.get(series, set()))
        rows = [MAKE[series](day) for day in days]
        return json.dumps(self.edit.get(series, lambda r: r)(rows)).encode()


def day_after(day: date) -> date:
    return day + timedelta(days=1)
