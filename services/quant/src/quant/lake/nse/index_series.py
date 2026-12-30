"""Ask NSE Indices for the Nifty 50's price and total-return series, and read its answers.

The site's own historical-data page calls this service. It moved from /Backpage.aspx/ to
/BackPage/ in 2026; the old address now answers with the site's home page. One request can cover
the whole history (checked from the Mac, 2026-12-30: 5,203 days from 2006 in each series).
"""

import json
from collections.abc import Callable, Mapping
from datetime import date
from enum import StrEnum
from typing import Any, Final

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.constants import INDEX_HEADERS, INDEX_NAME, INDEX_URL_TEMPLATE, MONTH_ABBREVIATIONS


class Series(StrEnum):
    PRICE = "price"
    TOTAL_RETURN = "total_return"


IndexFetch = Callable[[Series, date, date], bytes]
Post = Callable[[str, object, Mapping[str, str]], bytes]
Values = dict[str, float]  # our column name -> value

ENDPOINTS: Final = {Series.PRICE: "getHistoricaldatatabletoString", Series.TOTAL_RETURN: "getTotalReturnIndexString"}
DATE_FIELDS: Final = {Series.PRICE: "HistoricalDate", Series.TOTAL_RETURN: "Date"}
NAME_FIELDS: Final = {Series.PRICE: "INDEX_NAME", Series.TOTAL_RETURN: "Index Name"}
# The answer's net total return (NTR_Value) is not read: we do not use it, and it jumps against the
# gross series on 2024-10-28 and 2025-08-26.
VALUE_FIELDS: Final = {
    Series.PRICE: {"OPEN": "open", "HIGH": "high", "LOW": "low", "CLOSE": "close"},
    Series.TOTAL_RETURN: {"TotalReturnsIndex": "total_return"},
}
WRAPPER = "d"  # some answers arrive as {"d": "<the rows as a JSON string>"}


def index_fetch(post: Post) -> IndexFetch:
    """An IndexFetch that asks the real service through `post`."""

    def fetch(series: Series, first: date, last: date) -> bytes:
        # The service wants this odd single-quoted text, not JSON, inside `cinfo`.
        ask = (
            f"{{'name':'{INDEX_NAME}','startDate':'{_site_date(first)}',"
            f"'endDate':'{_site_date(last)}','indexName':'{INDEX_NAME}'}}"
        )
        return post(INDEX_URL_TEMPLATE.format(endpoint=ENDPOINTS[series]), {"cinfo": ask}, INDEX_HEADERS)

    return fetch


def parse_series(series: Series, data: bytes) -> dict[date, Values]:
    """The answer's values by day, oldest first; anything unexpected raises NSE_FORMAT_UNKNOWN."""
    found: dict[date, Values] = {}
    for row in _rows(series, data):
        day = _day(series, row)
        if day in found:
            raise _unknown(series, f"{day} is listed twice")
        found[day] = {name: _value(series, row, field, day) for field, name in VALUE_FIELDS[series].items()}
    return dict(sorted(found.items()))


def _site_date(day: date) -> str:
    return f"{day:%d}-{MONTH_ABBREVIATIONS[day.month - 1].title()}-{day:%Y}"


def _rows(series: Series, data: bytes) -> list[dict[str, Any]]:
    try:
        body = json.loads(data)
        if isinstance(body, dict) and WRAPPER in body:
            body = json.loads(body[WRAPPER])
    except (ValueError, TypeError) as err:
        raise _unknown(series, "the answer is not JSON") from err
    if not isinstance(body, list) or not all(isinstance(row, dict) for row in body):
        raise _unknown(series, "the answer is not a list of rows")
    return body


def _day(series: Series, row: dict[str, Any]) -> date:
    text = str(_field(series, row, DATE_FIELDS[series]))
    name = str(_field(series, row, NAME_FIELDS[series]))
    if name.upper() != INDEX_NAME:
        raise _unknown(series, f"asked for {INDEX_NAME}, got {name!r}")
    try:
        day, month, year = text.split()
        return date(int(year), MONTH_ABBREVIATIONS.index(month.upper()) + 1, int(day))
    except ValueError as err:
        raise _unknown(series, f"unreadable date {text!r}") from err


def _value(series: Series, row: dict[str, Any], field: str, day: date) -> float:
    text = _field(series, row, field)
    try:
        value = float(text)
    except (ValueError, TypeError) as err:
        raise _unknown(series, f"{day}: {field} is {text!r}, not a number") from err
    if not value > 0:  # also refuses NaN
        raise _unknown(series, f"{day}: {field} is {text!r}, not above zero")
    return value


def _field(series: Series, row: dict[str, Any], field: str) -> Any:
    if field not in row:
        raise _unknown(series, f"no {field} column; got {', '.join(row)}")
    return row[field]


def _unknown(series: Series, what: str) -> AppError:
    return AppError(ErrorCode.NSE_FORMAT_UNKNOWN, f"{INDEX_NAME} {series} series: {what}")
