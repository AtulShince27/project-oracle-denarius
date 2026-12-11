"""How each bhavcopy format names our columns.

Headers checked against real NSE files on 2026-12-11:
- CM 2006: SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,LAST,PREVCLOSE,TOTTRDQTY,TOTTRDVAL,TIMESTAMP,
  (no TOTALTRADES or ISIN; day not zero-padded, e.g. 2-JAN-2006)
- CM 2015 to 2024-07-05: the same plus TOTALTRADES,ISIN, (e.g. 09-MAR-2015)
- UDiFF from 2024-07-08: 34 columns (TradDt, TckrSymb, ClsPric, ...), ISO dates
Columns are matched by name, never by position.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Final

from quant.lake.nse.constants import MONTH_ABBREVIATIONS
from quant.lake.nse.urls import BhavcopyFormat

DATE_SEPARATOR: Final = "-"


def cm_date(text: str) -> date:
    """Parse NSE's CM dates ('2-JAN-2006', '09-MAR-2015') without the locale-dependent %b."""
    day, mon, year = text.split(DATE_SEPARATOR)
    return date(int(year), MONTH_ABBREVIATIONS.index(mon.upper()) + 1, int(day))


@dataclass(frozen=True)
class FormatSpec:
    columns: dict[str, str]  # our field -> the file's header name
    optional: frozenset[str]  # fields older files may lack; they become null
    parse_date: Callable[[str], date]
    source: str


FORMATS: Final[dict[BhavcopyFormat, FormatSpec]] = {
    BhavcopyFormat.CM: FormatSpec(
        columns={
            "date": "TIMESTAMP",
            "symbol": "SYMBOL",
            "series": "SERIES",
            "isin": "ISIN",
            "open": "OPEN",
            "high": "HIGH",
            "low": "LOW",
            "close": "CLOSE",
            "last": "LAST",
            "prev_close": "PREVCLOSE",
            "volume": "TOTTRDQTY",
            "turnover": "TOTTRDVAL",
            "trades": "TOTALTRADES",
        },
        optional=frozenset({"isin", "trades"}),
        parse_date=cm_date,
        source="nse_cm",
    ),
    BhavcopyFormat.UDIFF: FormatSpec(
        columns={
            "date": "TradDt",
            "symbol": "TckrSymb",
            "series": "SctySrs",
            "isin": "ISIN",
            "open": "OpnPric",
            "high": "HghPric",
            "low": "LwPric",
            "close": "ClsPric",
            "last": "LastPric",
            "prev_close": "PrvsClsgPric",
            "volume": "TtlTradgVol",
            "turnover": "TtlTrfVal",
            "trades": "TtlNbOfTxsExctd",
        },
        optional=frozenset(),
        parse_date=date.fromisoformat,
        source="nse_udiff",
    ),
}

FLOAT_FIELDS: Final = ("open", "high", "low", "close", "last", "prev_close", "turnover")
INT_FIELDS: Final = ("volume", "trades")
