from contextlib import nullcontext
from datetime import UTC, date, datetime

import pytest

from quant.lake.cli import EXIT_FAILED, EXIT_OK, main
from quant.lake.nse.backfill import rebuild_years, run_id_for, update_years
from quant.lake.nse.clean import clean_key
from quant.lake.storage import R2Storage
from tests.lake.nse.test_clean import Fetch, day_zip


@pytest.fixture(autouse=True)
def no_owner_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """The shipped overrides name real NSE listings that these made-up days do not have."""
    from quant.lake import cli

    monkeypatch.setattr(cli, "load_overrides", list)


NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
D2015, D2016 = date(2015, 3, 9), date(2016, 3, 9)


def sessions(year: int) -> list[date]:
    return {2015: [D2015], 2016: [D2016]}[year]


CHANGES = b"NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\nA,X,Y,10-MAR-2015\n"


def with_changes(fetch: Fetch) -> Fetch:
    """Backfill and update also rebuild the instrument table, which needs NSE's symbol-change list."""
    from quant.lake.nse.constants import SYMBOL_CHANGES_URL

    fetch.files[SYMBOL_CHANGES_URL] = CHANGES
    return fetch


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
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
    code = main(
        ["nse-backfill", "--from-year", "2015", "--to-year", "2015"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: storage,
        sessions_for=sessions,
    )
    assert code == EXIT_OK
    assert [key for key, _ in storage.list_objects("clean/prices/")] == [clean_key(2015)]


def test_cli_backfill_refuses_a_range_that_ends_before_it_starts(storage: R2Storage) -> None:
    with pytest.raises(SystemExit):
        main(["nse-backfill", "--from-year", "2016", "--to-year", "2015"], lake_factory=lambda: storage)


def test_cli_update_rebuilds_the_current_year(storage: R2Storage) -> None:
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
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


def test_one_backfill_is_one_run_so_every_year_keeps_its_snapshot(storage: R2Storage) -> None:
    years = list(range(2010, 2016))  # more years than SNAPSHOTS_KEPT

    def one_day(year: int) -> list[date]:
        return [date(year, 3, 9) if date(year, 3, 9).weekday() < 5 else date(year, 3, 10)]

    files = {}
    for year in years:
        day = one_day(year)[0]
        files[day] = day_zip(day).replace(b"09-MAR-2015", f"{day:%d}-MAR-{day:%Y}".encode())
    fetch = Fetch(files)
    rebuild_years(years, storage, fetch, now=NOW, sessions_for=one_day)  # writes clean files
    later = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
    rebuild_years(years, storage, fetch, now=later, sessions_for=one_day)  # snapshots them
    snapshotted = {key.split("year=")[1][:4] for key, _ in storage.list_objects("snapshots/")}
    assert snapshotted == {str(y) for y in years}


@pytest.mark.parametrize(
    ("latest", "years"),
    [
        (date(2026, 12, 10), [2026]),
        (date(2027, 1, 4), [2026, 2027]),
        (date(2027, 1, 29), [2026, 2027]),
        (date(2027, 2, 1), [2027]),
    ],
)
def test_update_in_january_also_rebuilds_last_year_so_late_december_is_never_missed(
    latest: date, years: list[int]
) -> None:
    assert update_years(latest) == years


def test_missing_lake_settings_stop_with_a_clear_error_not_a_traceback(capsys: pytest.CaptureFixture[str]) -> None:
    from quant.constants.errors import ErrorCode
    from quant.errors import AppError

    def unconfigured() -> R2Storage:
        raise AppError(ErrorCode.LAKE_NOT_CONFIGURED)

    code = main(["nse-update"], lake_factory=unconfigured, latest_session=lambda: D2015, sessions_for=sessions)
    assert code == EXIT_FAILED
    assert "LAKE_NOT_CONFIGURED" in capsys.readouterr().out


def test_an_unexpected_error_stops_the_run_with_a_code_and_names_the_skipped_years(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(year: int) -> list[date]:
        raise RuntimeError("calendar exploded")

    assert rebuild_years([2015, 2016], storage, Fetch({}), now=NOW, sessions_for=broken) == EXIT_FAILED
    out = capsys.readouterr().out
    assert "INTERNAL" in out
    assert "not attempted: 2016" in out


@pytest.mark.parametrize(
    "argv", [["--from-year", "2005", "--to-year", "2006"], ["--from-year", "2015", "--to-year", "2099"]]
)
def test_cli_backfill_refuses_years_outside_the_lake(storage: R2Storage, argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        main(["nse-backfill", *argv], lake_factory=lambda: storage, latest_session=lambda: date(2026, 12, 10))


def test_backfill_then_rebuilds_the_instrument_table_in_the_same_run(storage: R2Storage) -> None:
    from quant.lake.nse.constants import SYMBOL_CHANGES_URL
    from quant.lake.nse.instrument_table import INSTRUMENTS_KEY

    fetch = Fetch({D2015: zip_for(D2015)})
    fetch.files[SYMBOL_CHANGES_URL] = b"NAME OF THE COMPANY,OLD SYMBOL,NEW SYMBOL,EFFECTIVE DATE\nA,X,Y,10-MAR-2015\n"
    code = main(
        ["nse-backfill", "--from-year", "2015", "--to-year", "2015"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: storage,
        sessions_for=sessions,
        latest_session=lambda: date(2026, 12, 10),
    )
    assert code == EXIT_OK
    assert INSTRUMENTS_KEY in {key for key, _ in storage.list_objects("clean/instruments/")}
    run_ids = {key.split("/")[-1].split("-nse_")[0] for key, _ in storage.list_objects("runs/")}
    assert len(run_ids) == 1


def test_an_instrument_table_failure_is_logged_with_its_code_and_in_the_run_log(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    from quant.lake.nse.backfill import rebuild_instrument_table

    rebuild_years([2015], storage, Fetch({D2015: zip_for(D2015)}), now=NOW, sessions_for=sessions)
    code = rebuild_instrument_table(storage, Fetch({}), now=NOW, overrides=[])
    assert code == EXIT_FAILED
    out = capsys.readouterr().out
    assert "lake.nse.instruments.failed" in out
    assert "code=NSE_FILE_MISSING" in out
    assert "lake.nse.clean.stopped" not in out
    assert any("nse_instruments" in key for key, _ in storage.list_objects("runs/"))


def test_a_bug_in_the_instrument_build_is_logged_with_its_traceback(
    storage: R2Storage, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from quant.lake.nse import backfill

    def broken(*args: object, **kwargs: object) -> object:
        raise KeyError("isin")

    monkeypatch.setattr(backfill, "build_instruments", broken)
    assert backfill.rebuild_instrument_table(storage, Fetch({}), now=NOW, overrides=[]) == EXIT_FAILED
    out = capsys.readouterr().out
    assert "code=INTERNAL" in out
    assert "Traceback" in out


def test_the_table_is_not_rebuilt_after_the_price_run_stopped(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    from quant.constants.errors import ErrorCode
    from tests.lake.nse.test_clean import Refusing

    refusing = Refusing(storage, ErrorCode.LAKE_ACCESS_DENIED)
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
    code = main(
        ["nse-backfill", "--from-year", "2015", "--to-year", "2015"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: refusing,
        sessions_for=sessions,
        latest_session=lambda: date(2026, 12, 10),
    )
    assert code == EXIT_FAILED
    out = capsys.readouterr().out
    assert out.count("LAKE_ACCESS_DENIED") == 1
    assert "instruments.failed" not in out
    assert "not rebuilt" in out


def test_a_failed_price_year_still_fails_the_command_when_the_table_builds(storage: R2Storage) -> None:
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))  # 2016 has no file: that year fails
    code = main(
        ["nse-backfill", "--from-year", "2015", "--to-year", "2016"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: storage,
        sessions_for=sessions,
        latest_session=lambda: date(2026, 12, 10),
    )
    assert code == EXIT_FAILED
    assert any(key.endswith("instruments.parquet") for key, _ in storage.list_objects("clean/instruments/"))


def test_a_bad_override_file_stops_before_any_download(
    storage: R2Storage, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from quant.constants.errors import ErrorCode
    from quant.errors import AppError
    from quant.lake import cli

    def bad() -> list[object]:
        raise AppError(ErrorCode.LAKE_OVERRIDE_INVALID, "overrides.toml: link 1: name at least two listings")

    monkeypatch.setattr(cli, "load_overrides", bad)
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
    code = main(
        ["nse-update"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: storage,
        sessions_for=sessions,
        latest_session=lambda: D2015,
    )
    assert code == EXIT_FAILED
    assert fetch.asked == []
    assert "LAKE_OVERRIDE_INVALID" in capsys.readouterr().out


def test_the_standalone_instruments_command_is_gone() -> None:
    with pytest.raises(SystemExit):
        main(["nse-instruments"])


def test_a_run_log_that_cannot_be_written_is_a_warning_not_a_second_failure(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    from quant.constants.errors import ErrorCode
    from quant.errors import AppError
    from quant.lake.nse.backfill import rebuild_instrument_table

    rebuild_years([2015], storage, Fetch({D2015: zip_for(D2015)}), now=NOW, sessions_for=sessions)

    class NoRunLog(R2Storage):
        def __init__(self, inner: R2Storage) -> None:
            self.__dict__.update(inner.__dict__)

        def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None:
            if key.startswith("runs/"):
                raise AppError(ErrorCode.LAKE_UNAVAILABLE)
            R2Storage.put_bytes(self, key, data, overwrite=overwrite)

    assert rebuild_instrument_table(NoRunLog(storage), Fetch({}), now=NOW, overrides=[]) == EXIT_FAILED
    out = capsys.readouterr().out
    assert "could not be written to runs/" in out
    assert "LAKE_UNAVAILABLE" in out
