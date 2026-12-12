"""Read one day's bhavcopy zip, in either format, into the same typed table.

Prices stay exactly as NSE published them (unadjusted). Every series is kept;
filtering is for the research layer. Anything unexpected fails loudly with
NSE_FORMAT_UNKNOWN and the line and column involved; nothing is guessed.
"""

import csv
import io
import zipfile
import zlib
from collections.abc import Iterator
from datetime import date
from typing import Any, Final

import pyarrow as pa

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.nse.formats import (
    FLOAT_FIELDS,
    FORMATS,
    INT64_MAX,
    INT_FIELDS,
    PLAIN_DECIMAL,
    PLAIN_INTEGER,
    REQUIRED_FIELDS,
    FormatSpec,
)
from quant.lake.nse.urls import BhavcopyFile
from quant.logs import get_logger

ENCODING: Final = "utf-8-sig"
# Everything zipfile and zlib raise for a damaged, encrypted or unsupported member.
UNREADABLE_ZIP: Final = (
    zipfile.BadZipFile,
    zipfile.LargeZipFile,
    zlib.error,
    NotImplementedError,
    RuntimeError,
    EOFError,
    UnicodeDecodeError,
)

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
    except UNREADABLE_ZIP as err:
        raise _not_understood(file, f"unreadable zip ({type(err).__name__}: {err})") from err


TRAILING_COMMA = "(trailing comma)"  # how the error names CM's empty last column


class _CellError(ValueError):
    """A cell we read but refuse, with the reason in words."""


def _header_problem(names: tuple[str, ...], spec: FormatSpec) -> str:
    """Name what differs from the closest known layout, so a new NSE layout is easy to spot."""
    closest = max(spec.layouts, key=lambda layout: len(set(layout) & set(names)))
    missing = [n for n in closest if n not in names]
    unexpected = [n for n in names if n not in closest]
    duplicated = sorted({n for n in names if names.count(n) > 1})
    parts = [("missing", missing), ("unexpected", unexpected), ("repeated", duplicated)]
    found = "; ".join(f"{label} {', '.join(n or TRAILING_COMMA for n in cols)}" for label, cols in parts if cols)
    return f"unknown header ({found or 'columns out of order'})"


def _locate(header: list[str], spec: FormatSpec, file: BhavcopyFile) -> dict[str, int | None]:
    names = tuple(name.strip() for name in header)
    if names not in spec.layouts:
        raise _not_understood(file, _header_problem(names, spec))
    return {field: names.index(col) if col in names else None for field, col in spec.columns.items()}


def _number(text: str, field: str) -> float | int:
    pattern = PLAIN_INTEGER if field in INT_FIELDS else PLAIN_DECIMAL
    if not pattern.fullmatch(text):
        raise _CellError("is not a plain number")
    if field in INT_FIELDS:
        if int(text) > INT64_MAX:
            raise _CellError("is out of range")
        return int(text)
    return float(text)


def _cell(text: str, field: str, spec: FormatSpec) -> Value:
    if not text:
        return None
    if field == "date":
        return spec.parse_date(text)
    if field in FLOAT_FIELDS or field in INT_FIELDS:
        return _number(text, field)
    return text


def _records(reader: Any, file: BhavcopyFile) -> Iterator[list[str]]:
    """The CSV records, with the reader's own errors mapped to the catalogue."""
    try:
        yield from reader
    except csv.Error as err:
        raise _not_understood(file, f"line {reader.line_num}: {err}") from err


def _row(cells: list[str], index: dict[str, int | None], spec: FormatSpec, where: str) -> dict[str, Value]:
    row: dict[str, Value] = {}
    for field, position in index.items():
        text = cells[position].strip() if position is not None else ""
        column = spec.columns[field]
        try:
            row[field] = _cell(text, field, spec)
        except ValueError as err:
            reason = str(err) if isinstance(err, _CellError) else "is not understood"
            raise ValueError(f"{where}, column {column}: '{text}' {reason}") from err
        if row[field] is None and field in REQUIRED_FIELDS:
            raise ValueError(f"{where}, column {column}: empty")
    return row


def _rows(text: str, spec: FormatSpec, file: BhavcopyFile) -> Iterator[dict[str, Value]]:
    reader = csv.reader(io.StringIO(text))
    records = _records(reader, file)
    header = next(records, [])
    index = _locate(header, spec, file)
    for cells in records:
        where = f"line {reader.line_num}"
        if not cells:  # a truly empty line; a comma-only line is a short row and fails below
            continue
        if len(cells) != len(header):
            raise _not_understood(file, f"{where} has {len(cells)} cells, header has {len(header)}")
        try:
            row = _row(cells, index, spec, where)
        except ValueError as err:
            raise _not_understood(file, str(err)) from err
        if row["date"] != file.day:
            raise _not_understood(file, f"{where} is dated {row['date']}, expected {file.day}")
        yield row


def parse_bhavcopy(file: BhavcopyFile, data: bytes) -> pa.Table:
    spec = FORMATS[file.format]
    rows = list(_rows(_csv_text(file, data), spec, file))
    if not rows:
        raise _not_understood(file, "no rows after the header")
    columns: dict[str, list[Value]] = {name: [row.get(name) for row in rows] for name in PRICE_SCHEMA.names}
    columns["source"] = [spec.source] * len(rows)
    try:
        table = pa.table(columns, schema=PRICE_SCHEMA)
    except (pa.ArrowException, OverflowError) as err:  # last resort; values are range-checked above
        raise _not_understood(file, f"value out of range ({err})") from err
    get_logger().info(
        LogEvent.NSE_PARSE_SUCCEEDED,
        msg=f"Read {table.num_rows} rows from {file.name}",
        **{LogField.DAY: file.day.isoformat(), LogField.ROWS: table.num_rows, LogField.SOURCE: spec.source},
    )
    return table
