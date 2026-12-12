"""Read NSE's symbol-change list (symbolchange.csv): which ticker became which, and from when.

Header checked against NSE's file on 2026-12-11:
NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE (dates like 30-OCT-2019).
The company name is not used: names change on their own list and never decide identity.
"""

import csv
import io
from typing import Final

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.constants import SYMBOL_CHANGES_NAME
from quant.lake.nse.formats import cm_date
from quant.lake.nse.instruments import Rename

SYMBOL_CHANGES_LAYOUT: Final = ("NAME OF THE COMPANY", "OLD SYMBOL", "NEW SYMBOL", "EFFECTIVE DATE")
OLD, NEW, EFFECTIVE = (SYMBOL_CHANGES_LAYOUT.index(c) for c in ("OLD SYMBOL", "NEW SYMBOL", "EFFECTIVE DATE"))
ENCODING: Final = "utf-8-sig"


def _not_understood(what: str) -> AppError:
    code = ErrorCode.NSE_FORMAT_UNKNOWN
    return AppError(code, f"{AppError(code).detail} ({SYMBOL_CHANGES_NAME}: {what})")


def _rename(cells: list[str], line: int) -> Rename:
    if len(cells) != len(SYMBOL_CHANGES_LAYOUT):
        raise _not_understood(f"line {line} has {len(cells)} cells, header has {len(SYMBOL_CHANGES_LAYOUT)}")
    old, new, effective = (cells[i].strip() for i in (OLD, NEW, EFFECTIVE))
    for position, value in ((OLD, old), (NEW, new)):
        if not value:
            raise _not_understood(f"line {line}, column {SYMBOL_CHANGES_LAYOUT[position]}: empty")
    try:
        return Rename(old, new, cm_date(effective))
    except ValueError as err:
        column = SYMBOL_CHANGES_LAYOUT[EFFECTIVE]
        raise _not_understood(f"line {line}, column {column}: '{effective}' is not understood") from err


def parse_symbol_changes(data: bytes) -> list[Rename]:
    try:
        reader = csv.reader(io.StringIO(data.decode(ENCODING)))
        header = tuple(name.strip() for name in next(reader, []))
        if header != SYMBOL_CHANGES_LAYOUT:
            raise _not_understood(f"unknown header {','.join(header)}")
        renames = [_rename(cells, reader.line_num) for cells in reader if cells]
    except (UnicodeDecodeError, csv.Error) as err:
        raise _not_understood(f"unreadable ({type(err).__name__}: {err})") from err
    if not renames:
        raise _not_understood("no rows after the header")
    return renames
