"""The scheduled update's gate: skip when nothing is new, wait when NSE has not published yet."""

from contextlib import nullcontext
from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.cli import EXIT_FAILED, EXIT_OK, main
from quant.lake.nse.backfill import rebuild_and_link, rebuild_years
from quant.lake.nse.index_series import Series
from quant.lake.nse.update import Gate, check_latest
from quant.lake.nse.urls import bhavcopy_file
from quant.lake.storage import R2Storage
from tests.lake.nse.index_site import IndexSite
from tests.lake.nse.test_backfill import D2015, NOW, no_owner_overrides, sessions, with_changes, zip_for
from tests.lake.nse.test_clean import Fetch, Refusing

__all__ = ["no_owner_overrides"]  # the autouse fixture applies here too

LATER = date(2015, 3, 10)


def seeded(storage: R2Storage, *, instruments: bool = True) -> None:
    """2015 rebuilt to D2015; with `instruments`, the instruments table too, as nse-update leaves it."""
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
    if instruments:
        rebuild_and_link([2015], storage, fetch, now=NOW, sessions_for=sessions, overrides=[], index_fetch=IndexSite())
    else:
        rebuild_years([2015], storage, fetch, now=NOW, sessions_for=sessions)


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


def test_prices_current_but_instruments_behind_go_ahead_so_a_failed_table_is_retried(storage: R2Storage) -> None:
    seeded(storage, instruments=False)  # as if the instruments step failed after the prices were written
    assert check_latest(storage, Fetch({}), D2015, if_published=True) is Gate.GO


def test_a_bug_in_the_gate_stops_with_a_code_and_its_traceback(
    storage: R2Storage, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from quant.lake import cli

    def broken(*args: object, **kwargs: object) -> object:
        raise ValueError("corrupt parquet")

    monkeypatch.setattr(cli, "check_latest", broken)
    assert run_update(storage, with_changes(Fetch({})), D2015) == EXIT_FAILED
    out = capsys.readouterr().out
    assert "INTERNAL" in out
    assert "Traceback" in out


def test_holidays_on_new_years_day_check_last_year_without_refusing_the_range() -> None:
    fetch = Fetch({})
    code = main(
        ["nse-holidays", "--from-year", "2026", "--to-year", "2026"],
        fetch_factory=lambda: nullcontext(fetch),
        latest_session=lambda: date(2026, 12, 31),
    )
    assert code == EXIT_OK


def test_a_lake_refusal_while_looking_for_the_raw_file_stops(storage: R2Storage) -> None:
    seeded(storage)

    class NoRawReads(R2Storage):
        def __init__(self, inner: R2Storage) -> None:
            self.__dict__.update(inner.__dict__)

        def get_bytes(self, key: str) -> bytes:
            if key.startswith("raw/"):
                raise AppError(ErrorCode.LAKE_ACCESS_DENIED)
            return R2Storage.get_bytes(self, key)

    with pytest.raises(AppError) as info:
        check_latest(NoRawReads(storage), Fetch({}), LATER, if_published=True)
    assert info.value.code is ErrorCode.LAKE_ACCESS_DENIED


def without_latest_benchmark(storage: R2Storage) -> None:
    """Prices, instruments and PR file at D2015, but the index site had not posted that day yet."""
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
    late = IndexSite(drop={Series.PRICE: {D2015}, Series.TOTAL_RETURN: {D2015}})
    rebuild_and_link([2015], storage, fetch, now=NOW, sessions_for=sessions, overrides=[], index_fetch=late)


@pytest.mark.parametrize("if_published", [True, False])
def test_a_benchmark_one_session_behind_is_not_nothing_new(storage: R2Storage, if_published: bool) -> None:
    without_latest_benchmark(storage)
    assert check_latest(storage, Fetch({}), D2015, if_published=if_published) is Gate.BENCHMARK_BEHIND


def test_when_only_the_benchmark_is_behind_the_update_refreshes_only_that(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    without_latest_benchmark(storage)
    capsys.readouterr()
    fetch = Fetch({})
    code = main(
        ["nse-update"],
        fetch_factory=lambda: nullcontext(fetch),
        lake_factory=lambda: storage,
        sessions_for=sessions,
        latest_session=lambda: D2015,
    )
    assert code == EXIT_OK
    out = capsys.readouterr().out
    assert "lake.nse.benchmark.succeeded" in out
    assert "lake.nse.clean.year_finished" not in out  # the prices are not rebuilt
    assert fetch.asked == []
    assert check_latest(storage, fetch, D2015, if_published=False) is Gate.NOTHING_NEW


def test_a_benchmark_failure_fails_the_run_but_keeps_the_prices(
    storage: R2Storage, capsys: pytest.CaptureFixture[str]
) -> None:
    site = IndexSite(error=AppError(ErrorCode.NSE_BAD_RESPONSE))
    fetch = with_changes(Fetch({D2015: zip_for(D2015)}))
    code = rebuild_and_link([2015], storage, fetch, now=NOW, sessions_for=sessions, overrides=[], index_fetch=site)
    assert code == EXIT_FAILED
    out = capsys.readouterr().out
    assert "lake.nse.benchmark.failed" in out
    assert "NSE_BAD_RESPONSE" in out
    assert any(key.startswith("clean/prices/") for key, _ in storage.list_objects("clean/"))
