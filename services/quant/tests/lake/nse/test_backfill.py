from contextlib import nullcontext
from datetime import UTC, date, datetime

import pytest

from quant.lake.cli import EXIT_FAILED, EXIT_OK, main
from quant.lake.nse.backfill import rebuild_years, run_id_for, update_years
from quant.lake.nse.clean import clean_key
from quant.lake.storage import R2Storage
from tests.lake.nse.test_clean import Fetch, day_zip

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
D2015, D2016 = date(2015, 3, 9), date(2016, 3, 9)


def sessions(year: int) -> list[date]:
    return {2015: [D2015], 2016: [D2016]}[year]


def zip_for(day: date) -> bytes:
    stamp = f"{day:%d}-MAR-{day:%Y}"
    return day_zip(day).replace(b"09-MAR-2015", stamp.encode())


def test_each_year_is_rebuilt_into_its_own_clean_file(storage: R2Storage) -> None:
    fetch = Fetch({D2015: zip_for(D2015), D2016: zip_for(D2016)})
    assert rebuild_years([2015, 2016], storage, fetch, now=NOW, sessions_for=sessions) == EXIT_OK
    assert {key for key, _ in storage.list_objects("clean/")} == {clean_key(2015), clean_key(2016)}


def test_a_failed_year_fails_the_run_but_the_other_years_are_still_rebuilt(storage: R2Storage) -> None:
    fetch = Fetch({D2016: zip_for(D2016)})
    assert rebuild_years([2015, 2016], storage, fetch, now=NOW, sessions_for=sessions) == EXIT_FAILED
    assert clean_key(2016) in {key for key, _ in storage.list_objects("clean/")}


def test_run_ids_start_with_the_utc_time_so_they_sort_in_order() -> None:
    assert run_id_for(NOW).startswith("20261211T120000Z-")
    assert run_id_for(NOW) != run_id_for(NOW)


def test_update_rebuilds_the_year_of_the_latest_completed_session() -> None:
    assert update_years(date(2026, 12, 10)) == [2026]


def test_cli_backfill_rebuilds_the_years_asked_for(storage: R2Storage) -> None:
    fetch = Fetch({D2015: zip_for(D2015)})
    code = main(
        ["nse-backfill", "--from-year", "2015", "--to-year", "2015"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: storage,
        sessions_for=sessions,
    )
    assert code == EXIT_OK
    assert [key for key, _ in storage.list_objects("clean/")] == [clean_key(2015)]


def test_cli_backfill_refuses_a_range_that_ends_before_it_starts(storage: R2Storage) -> None:
    with pytest.raises(SystemExit):
        main(["nse-backfill", "--from-year", "2016", "--to-year", "2015"], lake_factory=lambda: storage)


def test_cli_update_rebuilds_the_current_year(storage: R2Storage) -> None:
    fetch = Fetch({D2015: zip_for(D2015)})
    code = main(
        ["nse-update"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: storage,
        sessions_for=sessions,
        latest_session=lambda: D2015,
    )
    assert code == EXIT_OK


def test_a_year_lists_its_nse_sessions_and_a_future_year_has_none() -> None:
    from quant.lake.nse.backfill import latest_session, sessions_in_year

    year = sessions_in_year(2015)
    assert year == sorted(year)
    assert {d.year for d in year} == {2015}
    assert date(2015, 1, 26) not in year  # Republic Day
    assert sessions_in_year(latest_session().year + 1) == []


def test_a_lake_that_refuses_stops_every_year_at_once(storage: R2Storage, capsys: pytest.CaptureFixture[str]) -> None:
    from quant.constants.errors import ErrorCode
    from tests.lake.nse.test_clean import Refusing

    refusing = Refusing(storage, ErrorCode.LAKE_ACCESS_DENIED)
    fetch = Fetch({D2015: zip_for(D2015), D2016: zip_for(D2016)})
    assert rebuild_years([2015, 2016], refusing, fetch, now=NOW, sessions_for=sessions) == EXIT_FAILED
    out = capsys.readouterr().out
    assert out.count("lake.nse.clean.stopped") == 1
    assert "LAKE_ACCESS_DENIED" in out
