from datetime import UTC, date, datetime

import pytest

from quant.lake.calendars import last_completed_session, missed_sessions
from quant.lake.constants import Market


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def test_us_session_is_complete_only_after_the_close() -> None:
    # Fri 2026-12-04; NYSE closes 21:00 UTC in winter.
    assert last_completed_session(Market.US, at("2026-12-04T20:59")) == date(2026, 12, 3)
    assert last_completed_session(Market.US, at("2026-12-04T21:01")) == date(2026, 12, 4)


def test_weekend_points_back_to_friday() -> None:
    assert last_completed_session(Market.US, at("2026-12-06T12:00")) == date(2026, 12, 4)
    assert last_completed_session(Market.INDIA, at("2026-12-06T12:00")) == date(2026, 12, 4)


def test_india_skips_exchange_holidays() -> None:
    # Christmas, Fri 2026-12-25, is an NSE/BSE holiday.
    assert last_completed_session(Market.INDIA, at("2026-12-26T12:00")) == date(2026, 12, 24)


def test_missed_sessions_counts_completed_sessions_after_the_latest_in_lake() -> None:
    now = at("2026-12-07T23:00")  # after Monday's US close
    assert missed_sessions(Market.US, date(2026, 12, 7), now) == 0
    assert missed_sessions(Market.US, date(2026, 12, 4), now) == 1
    assert missed_sessions(Market.US, date(2026, 12, 1), now) == 4


def test_missed_sessions_with_no_data_at_all_is_treated_as_stale() -> None:
    assert missed_sessions(Market.US, None, at("2026-12-07T23:00")) > 3


def test_india_beyond_library_coverage_falls_back_to_weekdays_with_a_warning(
    caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    # The calendar library records Indian holidays only to 2026.
    assert last_completed_session(Market.INDIA, at("2027-01-06T12:00")) == date(2027, 1, 5)
    assert "calendar.holidays.unconfirmed" in capsys.readouterr().out


def test_missed_sessions_beyond_coverage_counts_weekdays() -> None:
    # Fri 2027-01-01 counts as a weekday until NSE's 2027 holidays are recorded.
    assert missed_sessions(Market.INDIA, date(2026, 12, 31), at("2027-01-06T12:00")) == 3


def test_missed_sessions_is_zero_when_the_lake_is_ahead() -> None:
    assert missed_sessions(Market.US, date(2026, 12, 8), at("2026-12-07T23:00")) == 0
