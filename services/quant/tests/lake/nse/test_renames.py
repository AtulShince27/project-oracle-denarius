from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.instruments import Rename
from quant.lake.nse.renames import parse_symbol_changes

# NSE's real header (checked 2026-12-11) with made-up rows; real files never go into git.
HEADER = "NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE"


def csv_bytes(*lines: str) -> bytes:
    return ("\n".join(lines) + "\n").encode()


def test_reads_each_change_with_its_effective_day() -> None:
    data = csv_bytes(HEADER, " Alpha Test Limited,OLDTEST,NEWTEST,30-OCT-2019", "Beta Test Ltd,BETA,BETA2,2-JAN-2007")
    assert parse_symbol_changes(data) == [
        Rename("OLDTEST", "NEWTEST", date(2019, 10, 30)),
        Rename("BETA", "BETA2", date(2007, 1, 2)),
    ]


def test_a_company_name_with_commas_in_quotes_is_fine() -> None:
    data = csv_bytes(HEADER, '"Alpha, Test Limited",OLDTEST,NEWTEST,30-OCT-2019')
    assert parse_symbol_changes(data) == [Rename("OLDTEST", "NEWTEST", date(2019, 10, 30))]


@pytest.mark.parametrize(
    ("data", "hint"),
    [
        (csv_bytes("COMPANY,OLD,NEW,DATE", "A,X,Y,30-OCT-2019"), "unknown header"),
        (csv_bytes(HEADER), "no rows"),
        (csv_bytes(HEADER, "A,,NEWTEST,30-OCT-2019"), "OLD SYMBOL"),
        (csv_bytes(HEADER, "A,OLDTEST,NEWTEST,2019-10-30"), "EFFECTIVE DATE"),
        (csv_bytes(HEADER, "A,OLDTEST,NEWTEST"), "line 2 has 3 cells"),
        (b"<html>blocked</html>", "unknown header"),
        (b"\xff\xfe not utf-8", "unreadable"),
    ],
)
def test_anything_unexpected_is_not_understood(data: bytes, hint: str) -> None:
    with pytest.raises(AppError) as info:
        parse_symbol_changes(data)
    assert info.value.code is ErrorCode.NSE_FORMAT_UNKNOWN
    assert hint in info.value.detail
    assert "symbolchange.csv" in info.value.detail
