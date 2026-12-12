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


def test_empty_lines_are_skipped_without_counting_as_rows() -> None:
    rows = parse(DAY_2015, zipped(CM_HEADER, CM_ROWS[0], "", CM_ROWS[1], "", ""))
    assert [r["symbol"] for r in rows] == ["ALPHATEST", "BONDTEST"]


def test_a_comma_only_line_is_not_skipped_quietly() -> None:
    expect_format_error(DAY_2015, zipped(CM_HEADER, CM_ROWS[0], ",,,", CM_ROWS[1]), "line 3")


def test_a_row_shorter_than_the_header_fails_instead_of_becoming_nulls() -> None:
    cut = CM_ROWS[0].split("09-MAR-2015")[0] + "09-MAR-2015,"
    expect_format_error(DAY_2015, zipped(CM_HEADER, cut), "line 2 has 12 cells", "header has 14")


def test_a_row_longer_than_the_header_fails_instead_of_shifting_columns() -> None:
    shifted = UDIFF_ROWS[0].replace("ALPHA TEST LTD", "ALPHA, TEST LTD")
    expect_format_error(DAY_UDIFF, zipped(UDIFF_HEADER, shifted), "line 2 has 35 cells", "header has 34")


@pytest.mark.parametrize(
    ("column", "row"), [("SYMBOL", "," + CM_ROWS[0].split(",", 1)[1]), ("SERIES", CM_ROWS[0].replace(",EQ,", ",,"))]
)
def test_a_row_without_symbol_or_series_fails(column: str, row: str) -> None:
    expect_format_error(DAY_2015, zipped(CM_HEADER, row), "line 2", column, "empty")


@pytest.mark.parametrize("value", ["nan", "inf"])
def test_a_price_that_is_not_a_finite_number_fails(value: str) -> None:
    expect_format_error(DAY_2015, zipped(CM_HEADER, CM_ROWS[0].replace(",105.25,", f",{value},")), "CLOSE", value)


def test_a_damaged_zip_stream_is_not_understood() -> None:
    good = zipped(CM_HEADER, *(CM_ROWS * 200), compressed=True)
    middle = len(good) // 2
    damaged = good[:middle] + bytes(b ^ 0xFF for b in good[middle : middle + 40]) + good[middle + 40 :]
    expect_format_error(DAY_2015, damaged, "unreadable zip")


def test_a_volume_too_large_to_store_fails_instead_of_crashing() -> None:
    huge = CM_ROWS[0].replace(",1000,", ",99999999999999999999,")
    expect_format_error(DAY_2015, zipped(CM_HEADER, huge), "TOTTRDQTY", "out of range")


@pytest.mark.parametrize(
    ("header", "hint"),
    [
        (CM_HEADER.replace("ISIN,", "ISIN_CODE,"), "ISIN_CODE"),
        (CM_HEADER.replace("CLOSE,", "CLOSE,CLOSE,"), "CLOSE"),
        (CM_HEADER + "NEWCOL,", "NEWCOL"),
    ],
)
def test_a_header_that_matches_no_known_layout_is_not_understood(header: str, hint: str) -> None:
    expect_format_error(DAY_2015, zipped(header, *CM_ROWS), "unknown header", hint)


@pytest.mark.parametrize("value", ["1_000", "-5", "1e3", "12.5"])
def test_counts_must_be_plain_digits(value: str) -> None:
    expect_format_error(DAY_2015, zipped(CM_HEADER, CM_ROWS[0].replace(",1000,", f",{value},")), "TOTTRDQTY")


def test_an_oversized_cell_is_not_understood() -> None:
    expect_format_error(
        DAY_2015, zipped(CM_HEADER, CM_ROWS[0].replace("ALPHATEST", '"' + "A" * 200_000 + '"')), "line 2"
    )


def test_an_empty_date_says_the_cell_is_empty() -> None:
    expect_format_error(DAY_2015, zipped(CM_HEADER, CM_ROWS[0].replace("09-MAR-2015", "")), "TIMESTAMP", "empty")


def test_a_udiff_date_must_be_written_with_dashes() -> None:
    expect_format_error(DAY_UDIFF, zipped(UDIFF_HEADER, UDIFF_ROWS[0].replace("2026-12-10", "20261210", 1)), "TradDt")


# NSE re-issued some CM days (e.g. cm10JUL2017, cm13JUL2020) without the trailing comma, with CRLF
# line ends, and (2020) two-digit years and a folder inside the zip. Headers seen on 2026-12-12.
REISSUED_HEADER = CM_HEADER.removesuffix(",") + "\r"
REISSUED_ROW = "ALPHATEST,EQ,100,110,95.5,105.25,105,99.75,1000,104500.5,{date},42,INE000Z01011\r"


def test_a_reissued_cm_file_without_the_trailing_comma_is_read() -> None:
    rows = parse(DAY_2015, zipped(REISSUED_HEADER, REISSUED_ROW.format(date="09-MAR-2015")))
    assert (rows[0]["symbol"], rows[0]["isin"], rows[0]["trades"], rows[0]["close"]) == (
        "ALPHATEST",
        "INE000Z01011",
        42,
        105.25,
    )


def test_a_two_digit_year_in_a_cm_date_is_read() -> None:
    data = zipped(REISSUED_HEADER, REISSUED_ROW.format(date="09-Mar-15"), member="cm09MAR2015bhav.csv/bhav.csv")
    assert parse(DAY_2015, data)[0]["date"] == DAY_2015


def test_a_missing_trailing_column_is_named_in_the_error() -> None:
    header = CM_HEADER.removesuffix(",ISIN,")
    expect_format_error(DAY_2015, zipped(header, *CM_ROWS), "missing ISIN, (trailing comma)")
