from datetime import UTC, date, datetime, timedelta

import pytest

from quant.lake.calendars import WEEKEND_START, last_completed_session, missed_sessions, sessions_between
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
    # The calendar library records Indian holidays only to 2026. 12:00 UTC is 17:30 IST,
    # after the 15:30 close, so Wednesday's session itself is complete.
    assert last_completed_session(Market.INDIA, at("2027-01-06T12:00")) == date(2027, 1, 6)
    assert "calendar.holidays.unconfirmed" not in capsys.readouterr().out  # NSE's 2027 list is recorded
    assert last_completed_session(Market.INDIA, at("2028-01-05T12:00")) == date(2028, 1, 5)
    assert "calendar.holidays.unconfirmed" in capsys.readouterr().out  # 2028's is not


def test_missed_sessions_beyond_coverage_counts_weekdays() -> None:
    # Fri 2027-01-01 counts as a weekday until NSE's 2027 holidays are recorded:
    # Jan 1, 4, 5 and 6 (closed by 12:00 UTC).
    assert missed_sessions(Market.INDIA, date(2026, 12, 31), at("2027-01-06T12:00")) == 4


def test_missed_sessions_is_zero_when_the_lake_is_ahead() -> None:
    assert missed_sessions(Market.US, date(2026, 12, 8), at("2026-12-07T23:00")) == 0


def test_mixed_range_counts_real_sessions_then_weekdays() -> None:
    # 2026-12-20 (Sun) to 2027-01-05: Christmas is a holiday in covered 2026, so
    # missed = Dec 21-24, 28-31 (8) + Jan 1, 4, 5 (3 weekdays) = 11, not 12.
    assert missed_sessions(Market.INDIA, date(2026, 12, 20), at("2027-01-05T12:00")) == 11


def test_fallback_counts_today_once_the_exchange_has_closed() -> None:
    # Tue 2027-01-05: NSE closes 15:30 IST = 10:00 UTC.
    assert last_completed_session(Market.INDIA, at("2027-01-05T09:59")) == date(2027, 1, 4)
    assert last_completed_session(Market.INDIA, at("2027-01-05T10:01")) == date(2027, 1, 5)


def test_the_last_covered_day_still_uses_the_real_calendar(capsys: pytest.CaptureFixture[str]) -> None:
    assert last_completed_session(Market.INDIA, at("2026-12-31T12:00")) == date(2026, 12, 31)
    assert "calendar.holidays.unconfirmed" not in capsys.readouterr().out


def test_naive_datetimes_are_treated_as_utc() -> None:
    assert last_completed_session(Market.US, datetime(2026, 12, 4, 21, 1)) == date(2026, 12, 4)


def test_sessions_between_lists_trading_days_and_skips_holidays() -> None:
    assert sessions_between(Market.INDIA, date(2026, 12, 21), date(2026, 12, 27)) == [
        date(2026, 12, d) for d in (21, 22, 23, 24)
    ]


def test_sessions_between_past_library_coverage_counts_weekdays() -> None:
    assert sessions_between(Market.INDIA, date(2027, 1, 4), date(2027, 1, 10)) == [
        date(2027, 1, d) for d in (4, 5, 6, 7, 8)
    ]
    assert sessions_between(Market.INDIA, date(2027, 1, 10), date(2027, 1, 4)) == []


def test_sessions_between_starting_before_the_calendar_starts_from_its_first_session() -> None:
    assert sessions_between(Market.INDIA, date(2005, 12, 26), date(2006, 1, 3)) == [date(2006, 1, 2), date(2006, 1, 3)]


def test_sessions_between_past_library_coverage_warns_holidays_are_unconfirmed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    sessions_between(Market.INDIA, date(2027, 1, 4), date(2027, 12, 31))
    assert "calendar.holidays.unconfirmed" not in capsys.readouterr().out  # NSE's 2027 list is recorded
    sessions_between(Market.INDIA, date(2027, 12, 27), date(2028, 1, 7))
    out = capsys.readouterr().out
    assert "calendar.holidays.unconfirmed" in out
    assert "2028" in out


def test_india_uses_the_corrected_2013_muharram_holiday() -> None:
    # NSE moved Muharram 2013 from 14 to 15 November two days before; the library has the old date.
    week = sessions_between(Market.INDIA, date(2013, 11, 11), date(2013, 11, 18))
    assert week == [date(2013, 11, 11), date(2013, 11, 12), date(2013, 11, 13), date(2013, 11, 14), date(2013, 11, 18)]


def test_a_corrected_session_outside_the_range_is_not_added() -> None:
    assert sessions_between(Market.INDIA, date(2013, 11, 18), date(2013, 11, 19)) == [
        date(2013, 11, 18),
        date(2013, 11, 19),
    ]


def test_every_calendar_correction_lies_inside_the_librarys_coverage() -> None:
    # Past the coverage, corrections are not applied: holidays there go in EXTRA_HOLIDAYS instead.
    from quant.lake.calendars import _coverage_end
    from quant.lake.constants import SESSIONS_ADDED, SESSIONS_REMOVED

    for market in Market:
        for day in SESSIONS_ADDED[market] | SESSIONS_REMOVED[market]:
            assert day <= _coverage_end(market), f"{market} {day}: use EXTRA_HOLIDAYS past the coverage"


# Weekend and other special sessions NSE traded and the calendar library misses, each proved by
# NSE's daily file and by the next day's previous closes (m3 probe, 2026-12-13).
SPECIAL_SESSIONS = [
    date(2006, 4, 29),
    date(2006, 6, 25),
    date(2010, 2, 6),
    date(2012, 1, 7),
    date(2012, 3, 3),
    date(2012, 4, 28),
    date(2012, 9, 8),
    date(2013, 5, 11),
    date(2014, 3, 22),
    date(2015, 2, 28),
    date(2020, 2, 1),
    date(2024, 3, 2),
    date(2024, 5, 18),
    date(2026, 2, 1),
]


def test_a_special_saturday_session_is_a_session() -> None:
    assert sessions_between(Market.INDIA, date(2012, 1, 6), date(2012, 1, 9)) == [
        date(2012, 1, 6),
        date(2012, 1, 7),
        date(2012, 1, 9),
    ]


@pytest.mark.parametrize("day", SPECIAL_SESSIONS)
def test_every_known_special_session_is_a_session(day: date) -> None:
    assert sessions_between(Market.INDIA, day, day) == [day]


def test_a_weekday_muhurat_session_the_library_counts_is_left_out() -> None:
    # Diwali 2012: the library lists 13 November as a session; it was the one-hour Muhurat.
    week = sessions_between(Market.INDIA, date(2012, 11, 12), date(2012, 11, 16))
    assert date(2012, 11, 13) not in week
    assert date(2012, 11, 12) in week


def test_no_muhurat_session_is_ever_a_session() -> None:
    from quant.lake.constants import INDIA_MUHURAT_SESSIONS

    sessions = set(sessions_between(Market.INDIA, date(2006, 1, 1), date(2026, 12, 31)))
    assert not sessions & INDIA_MUHURAT_SESSIONS


def test_the_muhurat_list_covers_every_diwali_the_lake_holds() -> None:
    from quant.lake.constants import INDIA_MUHURAT_SESSIONS

    assert {day.year for day in INDIA_MUHURAT_SESSIONS} == set(range(2006, 2028))  # 2027: NSE/CMTR/78111


# NSE's weekday trading holidays for 2027 (circular NSE/CMTR/78111, 2026-12-22). The calendar
# library's coverage ends with 2026, so these come from INDIA_EXTRA_HOLIDAYS.
NSE_HOLIDAYS_2027 = [
    date(2027, 1, 26),
    date(2027, 3, 10),
    date(2027, 3, 22),
    date(2027, 3, 26),
    date(2027, 4, 14),
    date(2027, 4, 15),
    date(2027, 4, 19),
    date(2027, 5, 17),
    date(2027, 6, 16),
    date(2027, 10, 29),
]


@pytest.mark.parametrize("day", NSE_HOLIDAYS_2027)
def test_every_2027_nse_holiday_is_not_a_session(day: date) -> None:
    assert sessions_between(Market.INDIA, day, day) == []


def test_the_week_of_republic_day_2027_skips_only_the_holiday() -> None:
    assert sessions_between(Market.INDIA, date(2027, 1, 25), date(2027, 1, 29)) == [
        date(2027, 1, 25),
        date(2027, 1, 27),
        date(2027, 1, 28),
        date(2027, 1, 29),
    ]


def test_2027_has_the_weekdays_left_after_nse_s_ten_holidays() -> None:
    weekdays = sum(1 for d in range(365) if (date(2027, 1, 1) + timedelta(days=d)).weekday() < WEEKEND_START)
    sessions = sessions_between(Market.INDIA, date(2027, 1, 1), date(2027, 12, 31))
    assert len(sessions) == weekdays - len(NSE_HOLIDAYS_2027)  # 261 weekdays, 251 sessions
