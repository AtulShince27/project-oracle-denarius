"""Reading the corporate-actions file (Bc) inside a day's PR zip. Rows are made up in NSE's real layout."""

import io
import zipfile
from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.notices import Notice, due, read_notices
from tests.lake.nse.fixtures import zipped
from tests.lake.nse.test_pr_files import BC_HEADER

FRI, MON = date(2015, 3, 6), date(2015, 3, 9)


def read(*rows: str, member: str = "Bc060315.csv") -> list[Notice]:
    notices = read_notices(zipped(BC_HEADER, *rows, member=member), FRI)
    assert notices is not None
    return due(notices, FRI, MON)


def row(ex: str, purpose: str = "DIV - RS 2 PER SH", series: str = "EQ", record: str = " ") -> str:
    return f"{series},ALPHATEST,Alpha Test Ltd,{record}, , ,{ex}, , ,{purpose}   "


def test_a_notice_is_taken_from_the_file_of_its_own_ex_date() -> None:
    assert read(row("06/03/2015", record="08/03/2015")) == [
        Notice("ALPHATEST", "EQ", date(2015, 3, 6), date(2015, 3, 8), FRI, "DIV - RS 2 PER SH")
    ]


def test_an_ex_date_with_no_session_is_read_from_the_last_file_before_it() -> None:
    assert [n.ex_date for n in read(row("07/03/2015"), row("08/03/2015"))] == [date(2015, 3, 7), date(2015, 3, 8)]


def test_past_and_coming_ex_dates_are_left_to_their_own_day_s_file() -> None:
    assert read(row("05/03/2015"), row("09/03/2015"), row("31/12/2015")) == []


@pytest.mark.parametrize("ex", ["06/03/2015", "2015-03-06", "06-03-2015"])
def test_all_three_date_styles_nse_has_used_are_read(ex: str) -> None:
    assert [n.ex_date for n in read(row(ex))] == [FRI]


def test_a_notice_without_an_ex_date_is_kept_with_its_record_date() -> None:
    (notice,) = read(row(" ", "CONSOLIDATION RE1 TO RS10", record="11/03/2015"))
    assert (notice.ex_date, notice.record_date) == (None, date(2015, 3, 11))


def test_a_book_closure_stands_in_for_a_missing_record_date() -> None:
    (notice,) = read("BE,ALPHATEST,Alpha Test Ltd, ,14/03/2015,20/03/2015, , , ,CAPITAL REDUCTION")
    assert notice.record_date == date(2015, 3, 14)


def test_only_shares_are_read_not_bonds_or_funds() -> None:
    rows = [row("06/03/2015", series=s) for s in ("EQ", "BE", "BZ", "SM", "ST", "N1", "GS", "MF")]
    assert [n.series for n in read(*rows)] == ["EQ", "BE", "BZ", "SM", "ST"]


def test_a_comma_in_the_company_name_or_the_purpose_does_not_shift_the_columns() -> None:
    notices = read(
        "EQ,ALPHATEST,Alpha, Test Ltd, , , ,06/03/2015, , ,BONUS 1:1",
        "EQ,BETATEST,Beta Test Ltd, , , ,06/03/2015, , ,INT DIV-RS 5, SPL DIV-RS 4",
    )
    assert [(n.symbol, n.purpose) for n in notices] == [
        ("ALPHATEST", "BONUS 1:1"),
        ("BETATEST", "INT DIV-RS 5, SPL DIV-RS 4"),
    ]


def test_the_later_lower_case_file_name_is_found() -> None:
    assert len(read(row("06/03/2015"), member="bc06032015.csv")) == 1


@pytest.mark.parametrize(
    ("data", "hint"),
    [
        (zipped(BC_HEADER, member="Pr060315.csv"), "no corporate-actions file"),
        (zipped("SERIES,SYMBOL,PURPOSE", "EQ,ALPHATEST,DIV", member="Bc060315.csv"), "columns"),
        (zipped(BC_HEADER, row("6 March 2015"), member="Bc060315.csv"), "line 2"),
        (zipped(BC_HEADER, row("31/02/2015"), member="Bc060315.csv"), "line 2"),
        (b"PK\x03\x04 not a zip", "could not be read"),
    ],
)
def test_a_file_that_does_not_look_right_fails_loudly(data: bytes, hint: str) -> None:
    with pytest.raises(AppError) as info:
        read_notices(data, FRI)
    assert info.value.code is ErrorCode.NSE_FORMAT_UNKNOWN
    assert hint in info.value.detail
    assert "2015-03-06" in info.value.detail


def test_two_corporate_actions_files_in_one_zip_are_refused() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("Bc060315.csv", BC_HEADER)
        archive.writestr("bc06032015.csv", BC_HEADER)
    with pytest.raises(AppError, match="2 corporate-actions files"):
        read_notices(buffer.getvalue(), FRI)


def test_an_empty_file_is_told_apart_from_one_with_nothing_due() -> None:
    bond = "N1,BONDTEST,Bond Test Ltd, , , ,06/03/2015, , ,INTEREST PAYMENT"
    assert read_notices(zipped("", member="Bc060315.csv"), FRI) is None
    assert read_notices(zipped(BC_HEADER, member="Bc060315.csv"), FRI) is None  # NSE always lists something
    assert read_notices(zipped(BC_HEADER, bond, member="Bc060315.csv"), FRI) == []
