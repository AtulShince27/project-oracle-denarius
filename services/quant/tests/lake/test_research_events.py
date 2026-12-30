"""Adjusted prices: demergers, long absences, and the jumps no action explains."""

from datetime import timedelta
from pathlib import Path

import pytest

from quant.lake.research import Jump
from tests.lake.research_lake import D, Lake, column


@pytest.fixture
def lake(tmp_path: Path) -> Lake:
    return Lake(tmp_path)


@pytest.mark.parametrize("kind", ["demerger", "scheme"])
def test_a_demerger_is_measured_at_the_open_where_nse_finds_the_new_price(lake: Lake, kind: str) -> None:
    lake.company("IN-A", "ALPHA", [100])
    lake.trade("ALPHA", D[1], 63, first=60)
    lake.action(kind, D[1])
    rows = lake.rows()
    assert column(rows, "ret") == [None, 0.05]  # 60 to 63; the 40 went to shareholders as new shares
    assert column(rows, "adj_close") == [60, 63]
    assert column(rows, "adj_volume") == [100, 100]  # the number of shares did not change


def test_a_demerger_still_finding_its_price_after_the_open_is_measured_at_the_close(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100])
    lake.trade("ALPHA", D[1], 20, first=90)
    lake.action("demerger", D[1])
    assert column(lake.rows(), "ret") == [None, 0]


def test_a_demerger_that_opens_higher_changes_nothing(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 103])
    lake.action("scheme", D[1])
    assert column(lake.rows(), "ret") == [None, 0.03]


def test_a_dividend_on_a_demerger_s_day_is_not_counted_twice(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 60])
    lake.action("demerger", D[1])
    lake.action("dividend", D[1], cash=5.0)
    assert column(lake.rows(), "total_ret") == [None, 0]


def test_rights_entitlements_are_left_out(lake: Lake) -> None:
    lake.company("IN-RE", "ALPHA-RE", [10, 12], series="BE")
    lake.company("IN-RE1", "ALPHA-RE1", [10, 12], series="BE")
    lake.company("IN-A", "ALPHA", [10])
    assert (lake.rows("IN-RE"), lake.rows("IN-RE1")) == ([], [])


def test_a_company_back_after_a_long_absence_starts_afresh(lake: Lake) -> None:
    back = D[-1] + timedelta(days=200)
    lake.listed("IN-A", "ALPHA", D[0], back)
    lake.trade("ALPHA", D[0], 100)
    lake.trade("ALPHA", D[1], 110)
    lake.trade("ALPHA", back, 900)
    rows = lake.rows()
    assert column(rows, "ret") == [None, 0.1, None]
    assert column(rows, "total_ret") == [None, 0.1, None]
    assert [row["spell"] for row in rows] == [0, 0, 1]
    assert lake.jumps == []


def test_a_jump_at_the_open_that_stays_and_has_no_action_is_reported(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 50])
    lake.rows()
    assert lake.jumps == [Jump("IN-A", "ALPHA", D[1], D[0], 100, 50, 50, None)]
    lake.action("bonus", D[1], new=1, held=1)
    lake.rows()
    assert lake.jumps == []


def test_an_action_on_the_wrong_day_is_reported_twice(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 100, 20])
    lake.action("split", D[1], face_before=10.0, face_after=2.0)
    lake.rows()
    assert [(jump.day, jump.kinds) for jump in lake.jumps] == [(D[1], "split"), (D[2], None)]


@pytest.mark.parametrize(
    ("before", "first", "close"),
    [
        (100, 98, 45),  # a crash during the day
        (100, 70, 99),  # one odd trade at the open
        (100, 80, 80),  # NSE's widest daily band
        (0.10, 0.05, 0.05),  # one tick
    ],
)
def test_market_moves_are_not_reported(lake: Lake, before: float, first: float, close: float) -> None:
    lake.company("IN-A", "ALPHA", [before])
    lake.trade("ALPHA", D[1], close, first=first)
    lake.rows()
    assert lake.jumps == []


def test_a_special_dividend_explains_its_own_fall(lake: Lake) -> None:
    lake.company("IN-A", "ALPHA", [100, 40])
    lake.action("dividend", D[1], cash=60.0)
    lake.rows()
    assert lake.jumps == []
