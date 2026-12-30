from contextlib import nullcontext
from datetime import date, timedelta

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.calendars import sessions_between
from quant.lake.cli import main
from quant.lake.constants import EXIT_FAILED, EXIT_OK, Market
from quant.lake.nse.holidays import calendar_holidays, check_holidays
from quant.lake.nse.urls import bhavcopy_file

MUHARRAM_2013 = date(2013, 11, 15)
DIWALI_2013 = date(2013, 11, 4)


YEARS_2013_2014 = [date(2013, 1, 1) + timedelta(days=n) for n in range(730)]
DAY_BY_URL = {bhavcopy_file(day).url: day for day in YEARS_2013_2014}


class Fetch:
    """NSE as seen from here: files for some days, other errors for some, 404 for the rest."""

    def __init__(self, files: frozenset[date] = frozenset(), errors: dict[date, ErrorCode] | None = None) -> None:
        self.files, self.errors = files, errors or {}
        self.asked: list[date] = []

    def __call__(self, url: str) -> bytes:
        day = DAY_BY_URL[url]
        self.asked.append(day)
        if day in self.errors:
            raise AppError(self.errors[day])
        if day in self.files:
            return b"PK zip"
        raise AppError(ErrorCode.NSE_FILE_MISSING)


def test_the_holidays_are_the_days_the_calendar_has_no_session_for_weekends_included() -> None:
    days = calendar_holidays(Market.INDIA, date(2013, 11, 1), date(2013, 11, 30))
    weekends = [date(2013, 11, d) for d in (2, 9, 10, 16, 17, 23, 24, 30)]  # 3 November was Muhurat
    # 14 November is a session after the correction
    assert days == sorted([*weekends, DIWALI_2013, MUHARRAM_2013])


def test_a_saturday_with_an_nse_file_is_reported_as_a_missed_trading_day() -> None:
    saturday = date(2013, 6, 8)
    result = check_holidays(calendar_holidays(Market.INDIA, date(2013, 6, 1), date(2013, 6, 30)), Fetch({saturday}))
    assert result.trading_days == [saturday]


def test_a_holiday_with_no_nse_file_passes(capsys: pytest.CaptureFixture[str]) -> None:
    result = check_holidays([DIWALI_2013, MUHARRAM_2013], Fetch())
    assert result.trading_days == []
    assert result.unchecked == []
    assert "2 calendar holidays checked: none has an NSE file" in capsys.readouterr().out


def test_a_holiday_with_an_nse_file_is_reported_as_a_missed_trading_day(capsys: pytest.CaptureFixture[str]) -> None:
    result = check_holidays([DIWALI_2013, MUHARRAM_2013], Fetch(files=frozenset({MUHARRAM_2013})))
    assert result.trading_days == [MUHARRAM_2013]
    out = capsys.readouterr().out
    assert "lake.nse.holidays.trading_day_found" in out
    assert "2013-11-15" in out


def test_a_day_nse_would_not_answer_for_is_listed_as_unchecked_and_the_rest_go_on() -> None:
    fetch = Fetch(errors={DIWALI_2013: ErrorCode.NSE_UNAVAILABLE})
    result = check_holidays([DIWALI_2013, MUHARRAM_2013], fetch)
    assert result.unchecked == [(DIWALI_2013, ErrorCode.NSE_UNAVAILABLE)]
    assert fetch.asked == [DIWALI_2013, MUHARRAM_2013]


def test_cli_checks_every_holiday_in_the_years_and_needs_no_lake_key() -> None:
    fetch = Fetch()
    code = main(
        ["nse-holidays", "--from-year", "2013", "--to-year", "2013"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: pytest.fail("the holiday check must not touch the lake"),
        latest_session=lambda: date(2026, 12, 11),
    )
    assert code == EXIT_OK
    assert set(fetch.asked) == set(calendar_holidays(Market.INDIA, date(2013, 1, 1), date(2013, 12, 31)))


@pytest.mark.parametrize(
    "fetch", [Fetch(files=frozenset({MUHARRAM_2013})), Fetch(errors={MUHARRAM_2013: ErrorCode.NSE_UNAVAILABLE})]
)
def test_cli_fails_when_a_trading_day_is_found_or_a_day_is_unchecked(fetch: Fetch) -> None:
    code = main(
        ["nse-holidays", "--from-year", "2013", "--to-year", "2013"],
        fetch_factory=lambda: nullcontext(fetch),
        latest_session=lambda: date(2026, 12, 11),
    )
    assert code == EXIT_FAILED


def test_cli_stops_at_the_latest_session() -> None:
    fetch = Fetch()
    main(
        ["nse-holidays", "--from-year", "2013", "--to-year", "2013"],
        fetch_factory=lambda: nullcontext(fetch),
        latest_session=lambda: date(2013, 11, 8),  # a Friday: the weekend after it is not asked about
    )
    assert max(fetch.asked) < date(2013, 11, 8)


def test_a_known_muhurat_session_is_left_out_without_asking_nse(capsys: pytest.CaptureFixture[str]) -> None:
    from quant.lake.constants import INDIA_MUHURAT_SESSIONS

    muhurat = date(2014, 10, 23)
    assert muhurat in INDIA_MUHURAT_SESSIONS
    assert muhurat not in calendar_holidays(Market.INDIA, date(2014, 10, 1), date(2014, 10, 31))
    assert muhurat not in sessions_between(Market.INDIA, date(2014, 10, 1), date(2014, 10, 31))
    assert "1 Muhurat session left out" in _checked_line(date(2014, 10, 1), date(2014, 10, 31), capsys)


def _checked_line(first: date, last: date, capsys: pytest.CaptureFixture[str]) -> str:
    from quant.lake.nse.holidays import check_known_holidays

    check_known_holidays(Market.INDIA, first, last, Fetch())
    return next(line for line in capsys.readouterr().out.splitlines() if "holidays.checked" in line)
