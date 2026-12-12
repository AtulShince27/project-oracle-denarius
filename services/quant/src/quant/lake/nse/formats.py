"""The exact bhavcopy layouts we know, and how each names our columns.

Headers checked against real NSE files on 2026-12-11. A file must match one
of these layouts exactly (names, order, count); anything else is refused so a
new NSE layout is added on purpose, never half-read.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final

from quant.lake.nse.constants import MONTH_ABBREVIATIONS
from quant.lake.nse.urls import BhavcopyFormat

_CM_BASE: Final = ("SYMBOL", "SERIES", "OPEN", "HIGH", "LOW", "CLOSE", "LAST", "PREVCLOSE", "TOTTRDQTY", "TOTTRDVAL")
# The trailing "" is the empty name after CM's trailing comma.
CM_2006_LAYOUT: Final = (*_CM_BASE, "TIMESTAMP", "")  # e.g. cm02JAN2006: no trade count, no ISIN
CM_ISIN_LAYOUT: Final = (*_CM_BASE, "TIMESTAMP", "TOTALTRADES", "ISIN", "")  # e.g. cm09MAR2015 to cm05JUL2024
# Days NSE re-issued later, without the trailing comma (and CRLF line ends): cm10JUL2017, cm13JUL2020.
CM_ISIN_REISSUED_LAYOUT: Final = (*_CM_BASE, "TIMESTAMP", "TOTALTRADES", "ISIN")
UDIFF_LAYOUT: Final = (
    "TradDt", "BizDt", "Sgmt", "Src", "FinInstrmTp", "FinInstrmId", "ISIN", "TckrSymb", "SctySrs", "XpryDt",
    "FininstrmActlXpryDt", "StrkPric", "OptnTp", "FinInstrmNm", "OpnPric", "HghPric", "LwPric", "ClsPric", "LastPric",
    "PrvsClsgPric", "UndrlygPric", "SttlmPric", "OpnIntrst", "ChngInOpnIntrst", "TtlTradgVol", "TtlTrfVal",
    "TtlNbOfTxsExctd", "SsnId", "NewBrdLotQty", "Rmks", "Rsvd1", "Rsvd2", "Rsvd3", "Rsvd4",
)  # fmt: skip

CM_DATE_SEPARATOR: Final = "-"
# Re-issued CM files write '13-Jul-20'; the lake starts in 2006, so a two-digit year is 20YY.
SHORT_YEAR_DIGITS: Final = 2
SHORT_YEAR_CENTURY: Final = 2000
UDIFF_DATE_FORMAT: Final = "%Y-%m-%d"

# Numbers in both formats are plain digits with an optional decimal part. Anything
# else (nan, inf, 1e3, 1_000, signs, spaces) is refused rather than guessed.
PLAIN_DECIMAL: Final = re.compile(r"\d+(\.\d+)?")
PLAIN_INTEGER: Final = re.compile(r"\d+")
INT64_MAX: Final = 2**63 - 1

# A row is unusable without these; an empty one fails the file. Prices may be
# empty (null) and are judged by the lake's quality checks instead.
REQUIRED_FIELDS: Final = frozenset({"date", "symbol", "series"})
FLOAT_FIELDS: Final = ("open", "high", "low", "close", "last", "prev_close", "turnover")
INT_FIELDS: Final = ("volume", "trades")


def cm_date(text: str) -> date:
    """Parse NSE's CM dates ('2-JAN-2006', '09-MAR-2015', '13-Jul-20') without the locale-dependent %b."""
    day, mon, year = text.split(CM_DATE_SEPARATOR)
    full_year = int(year) + (SHORT_YEAR_CENTURY if len(year) == SHORT_YEAR_DIGITS else 0)
    return date(full_year, MONTH_ABBREVIATIONS.index(mon.upper()) + 1, int(day))


def udiff_date(text: str) -> date:
    return datetime.strptime(text, UDIFF_DATE_FORMAT).date()


@dataclass(frozen=True)
class FormatSpec:
    layouts: tuple[tuple[str, ...], ...]  # every header this format may have
    columns: dict[str, str]  # our field -> the file's header name (absent in a layout -> null)
    parse_date: Callable[[str], date]
    source: str


FORMATS: Final[dict[BhavcopyFormat, FormatSpec]] = {
    BhavcopyFormat.CM: FormatSpec(
        layouts=(CM_2006_LAYOUT, CM_ISIN_LAYOUT, CM_ISIN_REISSUED_LAYOUT),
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
        parse_date=cm_date,
        source="nse_cm",
    ),
    BhavcopyFormat.UDIFF: FormatSpec(
        layouts=(UDIFF_LAYOUT,),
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
        parse_date=udiff_date,
        source="nse_udiff",
    ),
}
