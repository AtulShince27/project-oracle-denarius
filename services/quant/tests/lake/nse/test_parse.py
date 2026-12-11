import io
import zipfile
from datetime import date

import pyarrow as pa
import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.parse import PRICE_SCHEMA, parse_bhavcopy
from quant.lake.nse.urls import bhavcopy_file
from tests.lake.nse.fixtures import (
    CM_2006_HEADER,
    CM_2006_ROWS,
    CM_HEADER,
    CM_ROWS,
    UDIFF_HEADER,
    UDIFF_ROWS,
    zipped,
)

DAY_2006 = date(2006, 1, 2)
DAY_2015 = date(2015, 3, 9)
DAY_UDIFF = date(2026, 12, 10)


def parse(day: date, data: bytes) -> list[dict[str, object]]:
    return parse_bhavcopy(bhavcopy_file(day), data).to_pylist()


def test_an_early_cm_file_has_no_isin_or_trade_count_and_a_short_day() -> None:
    rows = parse(DAY_2006, zipped(CM_2006_HEADER, *CM_2006_ROWS))
    assert rows[0] == {
        "date": DAY_2006,
        "symbol": "ALPHATEST",
        "series": "EQ",
        "isin": None,
        "open": 100.0,
        "high": 110.0,
        "low": 95.5,
        "close": 105.25,
        "last": 105.0,
        "prev_close": 99.75,
        "volume": 1000,
        "turnover": 104500.5,
        "trades": None,
        "source": "nse_cm",
    }
    assert rows[1]["series"] == "BE"


def test_a_later_cm_file_carries_isin_and_trade_count_and_keeps_every_series() -> None:
    rows = parse(DAY_2015, zipped(CM_HEADER, *CM_ROWS))
    assert [(r["symbol"], r["series"], r["isin"], r["trades"]) for r in rows] == [
        ("ALPHATEST", "EQ", "INE000Z01011", 42),
        ("BONDTEST", "N3", "INE000Z07022", 1),
    ]
    assert rows[0]["date"] == DAY_2015


def test_a_udiff_file_maps_its_own_names_to_the_same_row_shape() -> None:
    rows = parse(DAY_UDIFF, zipped(UDIFF_HEADER, *UDIFF_ROWS))
    first = rows[0]
    assert (first["symbol"], first["series"], first["isin"]) == ("ALPHATEST", "EQ", "INE000Z01011")
    assert (first["open"], first["close"], first["prev_close"]) == (100.0, 105.25, 99.75)
    assert (first["volume"], first["turnover"], first["trades"]) == (1000, 104500.5, 42)
    assert first["date"] == DAY_UDIFF
    assert first["source"] == "nse_udiff"
    assert rows[1]["series"] == "GB"


def test_every_format_produces_exactly_the_same_schema() -> None:
    tables = [
        parse_bhavcopy(bhavcopy_file(DAY_2006), zipped(CM_2006_HEADER, *CM_2006_ROWS)),
        parse_bhavcopy(bhavcopy_file(DAY_2015), zipped(CM_HEADER, *CM_ROWS)),
        parse_bhavcopy(bhavcopy_file(DAY_UDIFF), zipped(UDIFF_HEADER, *UDIFF_ROWS)),
    ]
    assert all(t.schema.equals(PRICE_SCHEMA) for t in tables)
    assert pa.concat_tables(tables).num_rows == 6


def test_an_empty_price_cell_becomes_null_not_zero() -> None:
    row = CM_ROWS[0].replace(",100,110,", ",,110,")
    assert parse(DAY_2015, zipped(CM_HEADER, row))[0]["open"] is None


def expect_format_error(day: date, data: bytes, *hints: str) -> None:
    with pytest.raises(AppError) as info:
        parse_bhavcopy(bhavcopy_file(day), data)
    assert info.value.code is ErrorCode.NSE_FORMAT_UNKNOWN
    for hint in hints:
        assert hint in info.value.detail


def test_a_missing_required_column_is_named_in_the_error() -> None:
    expect_format_error(DAY_2015, zipped(CM_HEADER.replace("CLOSE,", "CLOSING,"), *CM_ROWS), "CLOSE")


def test_a_cm_header_inside_a_udiff_day_is_not_understood() -> None:
    expect_format_error(DAY_UDIFF, zipped(CM_HEADER, *CM_ROWS), "TckrSymb")


def test_a_file_with_a_header_but_no_rows_fails_loudly() -> None:
    expect_format_error(DAY_2015, zipped(CM_HEADER), "no rows")


def test_a_row_dated_another_day_fails_and_names_its_line() -> None:
    stray = CM_ROWS[1].replace("09-MAR-2015", "06-MAR-2015")
    expect_format_error(DAY_2015, zipped(CM_HEADER, CM_ROWS[0], stray), "line 3", "2015-03-06")


def test_a_number_that_is_not_a_number_fails_and_names_line_and_column() -> None:
    bad = CM_ROWS[0].replace(",105.25,", ",1o5.25,")
    expect_format_error(DAY_2015, zipped(CM_HEADER, bad), "line 2", "CLOSE", "1o5.25")


def test_bytes_that_are_not_a_zip_file_are_not_understood() -> None:
    expect_format_error(DAY_2015, b"PK\x03\x04 truncated", "zip")


def test_a_zip_holding_more_than_one_file_is_not_understood() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.csv", CM_HEADER)
        archive.writestr("b.csv", CM_HEADER)
    expect_format_error(DAY_2015, buffer.getvalue(), "2 files")


def test_parsing_logs_rows_read_for_the_day(capsys: pytest.CaptureFixture[str]) -> None:
    parse(DAY_2015, zipped(CM_HEADER, *CM_ROWS))
    out = capsys.readouterr().out
    assert "lake.nse.parse.succeeded" in out
    assert "Read 2 rows" in out


def test_a_date_in_an_unknown_style_fails_and_names_the_column() -> None:
    odd = CM_ROWS[0].replace("09-MAR-2015", "2015/03/09")
    expect_format_error(DAY_2015, zipped(CM_HEADER, odd), "line 2", "TIMESTAMP", "2015/03/09")


def test_blank_lines_are_skipped_without_counting_as_rows() -> None:
    rows = parse(DAY_2015, zipped(CM_HEADER, CM_ROWS[0], "", ",,,", CM_ROWS[1], ""))
    assert [r["symbol"] for r in rows] == ["ALPHATEST", "BONDTEST"]
