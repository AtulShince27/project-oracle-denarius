"""What a rights share cost: NSE gives the premium, and the face value comes from splits and market-cap files."""

import io
import zipfile
from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.actions import Action, ActionResult, Reason
from quant.lake.nse.face_values import price_rights, read_face_values
from quant.lake.nse.purpose_words import Kind

DAY = date(2025, 1, 1)
RIGHTS = Action("IN-A", "ALPHATEST", date(2020, 6, 1), Kind.RIGHTS, new=1, held=4, premium=40.0, purpose="RIGHTS")
HEADER = (
    "Trade Date,Symbol,Series,Security Name,Category,Last Trade Date,Face Value(Rs.),Issue Size,"
    "Close Price/Paid up value(Rs.),Market Cap(Rs.)              "
)


def pr_zip(*lines: str, member: str = "MCAP01012025.csv") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("Readme.txt", "made up")
        if lines:
            archive.writestr(member, "\n".join(lines))
    return buffer.getvalue()


def line(symbol: str, face: str, series: str = "EQ") -> str:
    return f"01 JAN 2025,{symbol},{series},ALPHA TEST LTD   ,Listed    ,01 JAN 2025,   {face},  100,  236.80,  23680.00"


def change(day: date, before: float, after: float) -> Action:
    return Action("IN-A", "ALPHATEST", day, Kind.SPLIT, face_before=before, face_after=after)


def issue_price(*others: Action, now: float | None = None, then: float | None = None) -> float | None:
    result = ActionResult([RIGHTS, *others])
    price_rights(result, lambda _action: now, lambda _action: then)
    return result.actions[0].issue_price


@pytest.mark.parametrize("member", ["MCAP01012025.csv", "mcap01012026.csv"])
def test_face_values_come_from_the_market_cap_file(member: str) -> None:
    data = pr_zip(HEADER, line("ALPHATEST", "5.00"), line("SMALLTEST", "10.00", "SM"), member=member)
    assert read_face_values(data, DAY) == {"ALPHATEST": 5.0, "SMALLTEST": 10.0}


def test_older_zips_have_no_such_file_and_bonds_are_skipped() -> None:
    assert read_face_values(pr_zip(), DAY) == {}
    assert read_face_values(pr_zip(HEADER, line("ALPHATEST", "1000.00", "N1")), DAY) == {}


def test_a_face_value_that_is_no_number_is_left_out() -> None:
    data = pr_zip(HEADER, line("ALPHATEST", "-"), line("BETATEST", "2.00"), "short,row")
    assert read_face_values(data, DAY) == {"BETATEST": 2.0}


def test_a_file_in_another_shape_is_refused() -> None:
    with pytest.raises(AppError) as failure:
        read_face_values(pr_zip("Symbol,Something"), DAY)
    assert failure.value.code is ErrorCode.NSE_FORMAT_UNKNOWN


def test_the_issue_price_is_the_premium_plus_the_face_value() -> None:
    assert issue_price(now=10.0) == 50


def test_a_split_since_then_gives_the_face_value_before_it() -> None:
    assert issue_price(change(date(2022, 1, 3), 5, 1), change(date(2021, 1, 4), 10, 5), now=1.0) == 50


def test_the_last_split_before_it_counts_more_than_today_s_value() -> None:
    assert issue_price(change(date(2019, 1, 1), 10, 1), now=10.0) == 41  # consolidated later, unknown to us


def test_a_company_gone_since_is_looked_up_in_that_day_s_own_file() -> None:
    assert issue_price(then=2.0) == 42


def test_an_unknown_face_value_is_for_review() -> None:
    result = ActionResult([RIGHTS])
    price_rights(result, lambda _action: None, lambda _action: None)
    assert result.actions[0].issue_price is None
    (review,) = result.reviews
    assert (review.reason, review.symbol, review.ex_date) == (Reason.NO_FACE_VALUE, "ALPHATEST", RIGHTS.ex_date)


def test_a_price_the_owner_gave_stays() -> None:
    owner = Action("IN-A", "ALPHATEST", DAY, Kind.RIGHTS, new=1, held=4, issue_price=45.0)
    result = ActionResult([owner])
    price_rights(result, lambda _action: 10.0, lambda _action: 10.0)
    assert result.actions == [owner]
