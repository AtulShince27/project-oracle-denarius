"""The scheduled update's gate: skip when nothing is new, wait when NSE has not published yet."""

from contextlib import nullcontext
from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.cli import EXIT_FAILED, EXIT_OK, main
from quant.lake.nse.backfill import rebuild_years
from quant.lake.nse.update import Gate, check_latest
from quant.lake.nse.urls import bhavcopy_file
from quant.lake.storage import R2Storage
from tests.lake.nse.test_backfill import D2015, NOW, no_owner_overrides, sessions, with_changes, zip_for
from tests.lake.nse.test_clean import Fetch, Refusing

__all__ = ["no_owner_overrides"]  # the autouse fixture applies here too

LATER = date(2015, 3, 10)


def seeded(storage: R2Storage) -> None:
    rebuild_years([2015], storage, Fetch({D2015: zip_for(D2015)}), now=NOW, sessions_for=sessions)


def test_a_latest_session_already_in_the_clean_year_is_nothing_new(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    seeded(storage)
    fetch = Fetch({})
    assert check_latest(storage, fetch, D2015, if_published=True) is Gate.NOTHING_NEW
    assert fetch.asked == []
    assert "lake.nse.update.nothing_new" in capsys.readouterr().out


def test_a_newer_session_goes_ahead_without_the_flag(storage: R2Storage) -> None:
    seeded(storage)
    fetch = Fetch({})
    assert check_latest(storage, fetch, LATER, if_published=False) is Gate.GO
    assert fetch.asked == []  # the rebuild downloads it, and fails loudly if it is missing


def test_with_the_flag_an_unpublished_file_waits_for_the_next_run(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    seeded(storage)
    assert check_latest(storage, Fetch({}), LATER, if_published=True) is Gate.NOT_PUBLISHED
    out = capsys.readouterr().out
    assert "lake.nse.update.not_published" in out
    assert "2015-03-10" in out


def test_with_the_flag_a_published_file_is_kept_and_the_update_goes_ahead(storage: R2Storage) -> None:
    seeded(storage)
    fetch = Fetch({LATER: zip_for(LATER)})
    assert check_latest(storage, fetch, LATER, if_published=True) is Gate.GO
    assert storage.get_bytes(bhavcopy_file(LATER).raw_key) == zip_for(LATER)


def test_a_year_with_no_clean_file_yet_goes_ahead(storage: R2Storage) -> None:
    assert check_latest(storage, Fetch({}), D2015, if_published=False) is Gate.GO


def test_other_nse_errors_are_not_mistaken_for_a_late_file(storage: R2Storage) -> None:
    seeded(storage)

    def blocked(url: str) -> bytes:
        raise AppError(ErrorCode.NSE_ACCESS_DENIED)

    with pytest.raises(AppError) as info:
        check_latest(storage, blocked, LATER, if_published=True)
    assert info.value.code is ErrorCode.NSE_ACCESS_DENIED


def run_update(storage: R2Storage, fetch: Fetch, latest: date, *flags: str) -> int:
    return main(
        ["nse-update", *flags],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: storage,
        sessions_for=sessions,
        latest_session=lambda: latest,
    )


def test_cli_update_skips_when_nothing_is_new(storage: R2Storage) -> None:
    seeded(storage)
    before = {key for key, _ in storage.list_objects("runs/")}
    fetch = with_changes(Fetch({}))
    assert run_update(storage, fetch, D2015) == EXIT_OK
    assert fetch.asked == []
    assert {key for key, _ in storage.list_objects("runs/")} == before


def test_cli_update_with_the_flag_exits_cleanly_when_nse_is_late(storage: R2Storage) -> None:
    seeded(storage)
    assert run_update(storage, with_changes(Fetch({})), LATER, "--if-published") == EXIT_OK


def test_cli_update_stops_with_a_code_when_the_lake_refuses_the_check(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    refusing = Refusing(storage, ErrorCode.LAKE_ACCESS_DENIED)
    assert run_update(refusing, with_changes(Fetch({})), D2015) == EXIT_FAILED
    assert "LAKE_ACCESS_DENIED" in capsys.readouterr().out
