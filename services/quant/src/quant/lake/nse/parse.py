"""Read one day's bhavcopy zip, in either format, into the same typed table.

Prices stay exactly as NSE published them (unadjusted). Every series is kept;
filtering is for the research layer. Anything unexpected fails loudly with
NSE_FORMAT_UNKNOWN and the line and column involved; nothing is guessed.
"""

import csv
import io
import zipfile
from collections.abc import Callable, Iterator
from datetime import date
from typing import Any, Final

import pyarrow as pa

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.nse.formats import FLOAT_FIELDS, FORMATS, INT_FIELDS, FormatSpec
from quant.lake.nse.urls import BhavcopyFile
from quant.logs import get_logger

ENCODING: Final = "utf-8-sig"
FIRST_DATA_LINE: Final = 2

_PRICE_FIELDS: list["pa.Field[Any]"] = [
    pa.field("date", pa.date32()),
    pa.field("symbol", pa.string()),
    pa.field("series", pa.string()),
    pa.field("isin", pa.string()),
    pa.field("open", pa.float64()),
    pa.field("high", pa.float64()),
    pa.field("low", pa.float64()),
    pa.field("close", pa.float64()),
    pa.field("last", pa.float64()),
    pa.field("prev_close", pa.float64()),
    pa.field("volume", pa.int64()),
    pa.field("turnover", pa.float64()),
    pa.field("trades", pa.int64()),
    pa.field("source", pa.string()),
]
PRICE_SCHEMA: Final = pa.schema(_PRICE_FIELDS)

Value = str | float | int | date | None


def _not_understood(file: BhavcopyFile, what: str) -> AppError:
    code = ErrorCode.NSE_FORMAT_UNKNOWN
    return AppError(code, f"{AppError(code).detail} ({file.name}: {what})")


def _csv_text(file: BhavcopyFile, data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.namelist()
            if len(members) != 1:
                raise _not_understood(file, f"zip holds {len(members)} files, expected 1")
            return archive.read(members[0]).decode(ENCODING)
    except (zipfile.BadZipFile, UnicodeDecodeError) as err:
        raise _not_understood(file, f"unreadable zip ({type(err).__name__})") from err


def _locate(header: list[str], spec: FormatSpec, file: BhavcopyFile) -> dict[str, int | None]:
    names = [name.strip() for name in header]
    missing = [col for field, col in spec.columns.items() if col not in names and field not in spec.optional]
    if missing:
        raise _not_understood(file, f"missing column(s) {', '.join(missing)}")
    return {field: names.index(col) if col in names else None for field, col in spec.columns.items()}


def _converter(field: str) -> Callable[[str], Value]:
    if field in FLOAT_FIELDS:
        return float
    if field in INT_FIELDS:
        return int
    return str


def _cell(cells: list[str], index: int | None, field: str, spec: FormatSpec) -> Value:
    text = cells[index].strip() if index is not None and index < len(cells) else ""
    if not text:
        return None
    if field == "date":
        return spec.parse_date(text)
    return _converter(field)(text)


def _rows(text: str, spec: FormatSpec, file: BhavcopyFile) -> Iterator[dict[str, Value]]:
    reader = csv.reader(io.StringIO(text))
    index = _locate(next(reader, []), spec, file)
    for line, cells in enumerate(reader, start=FIRST_DATA_LINE):
        if not any(cell.strip() for cell in cells):
            continue
        row: dict[str, Value] = {}
        for field, position in index.items():
            try:
                row[field] = _cell(cells, position, field, spec)
            except ValueError as err:
                raw = cells[position] if position is not None else ""
                raise _not_understood(file, f"line {line}, column {spec.columns[field]}: '{raw}'") from err
        if row["date"] != file.day:
            raise _not_understood(file, f"line {line} is dated {row['date']}, expected {file.day}")
        yield row


def parse_bhavcopy(file: BhavcopyFile, data: bytes) -> pa.Table:
    spec = FORMATS[file.format]
    rows = list(_rows(_csv_text(file, data), spec, file))
    if not rows:
        raise _not_understood(file, "no rows after the header")
    columns: dict[str, list[Value]] = {name: [row.get(name) for row in rows] for name in PRICE_SCHEMA.names}
    columns["source"] = [spec.source] * len(rows)
    table = pa.table(columns, schema=PRICE_SCHEMA)
    get_logger().info(
        LogEvent.NSE_PARSE_SUCCEEDED,
        msg=f"Read {table.num_rows} rows from {file.name}",
        **{LogField.DAY: file.day.isoformat(), LogField.ROWS: table.num_rows, LogField.SOURCE: spec.source},
    )
    return table
