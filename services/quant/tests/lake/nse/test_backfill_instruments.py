"""The instrument table at the end of nse-backfill and nse-update: same run, failures, skips."""

from contextlib import nullcontext
from datetime import date

import pytest

from quant.lake.cli import EXIT_FAILED, EXIT_OK, main
from quant.lake.nse.backfill import rebuild_years
from quant.lake.storage import R2Storage
from tests.lake.nse.test_backfill import D2015, NOW, no_owner_overrides, sessions, with_changes, zip_for
from tests.lake.nse.test_clean import Fetch

__all__ = ["no_owner_overrides"]  # the autouse fixture applies here too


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
