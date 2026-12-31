"""The quant service's local copy of the lake: complete sets only, and only what changed is fetched."""

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake import local_copy
from quant.lake.local_copy import LakeCopy, Refresh, StoppedError
from quant.lake.nse.action_table import ACTION_SCHEMA
from quant.lake.nse.constants import ACTIONS_KEY, CLEAN_PRICES_KEY_TEMPLATE
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.storage import R2Storage
from tests.lake.copied_lake import MON, PRICES, THU, WED, Lake
from tests.lake.research_lake import parquet

THURSDAY_EVENING = datetime(2015, 3, 5, 14, 40, tzinfo=UTC)  # 20:10 in India, while the nightly job runs


@pytest.fixture
def lake(storage: R2Storage) -> Lake:
    return Lake(storage)


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(local_copy, "now", lambda: THURSDAY_EVENING)


def waiting_line(output: str) -> str:
    return next(line for line in output.splitlines() if "lake.copy.waiting" in line)


def test_the_first_refresh_brings_a_complete_copy(lake: Lake, tmp_path: Path) -> None:
    lake.publish(WED)
    copy = LakeCopy(lake, tmp_path / "not" / "there-yet")
    assert copy.current is None
    assert copy.refresh() is Refresh.UPDATED
    assert copy.current is not None
    assert copy.current.through == WED
    for key in (PRICES, HISTORY_KEY, ACTIONS_KEY):
        assert Path(copy.current.locate(key)).read_bytes() == lake.get_bytes(key)


def test_nothing_is_fetched_when_nothing_changed(lake: Lake, tmp_path: Path) -> None:
    lake.publish(WED)
    copy = LakeCopy(lake, tmp_path)
    copy.refresh()
    before = copy.current
    lake.gets.clear()
    assert copy.refresh() is Refresh.UNCHANGED
    assert copy.current is before
    assert lake.gets == []


def test_only_changed_files_are_fetched_and_exactly_the_versions_listed(lake: Lake, tmp_path: Path) -> None:
    lake.prices(date(2014, 3, 4))
    lake.publish(WED)
    copy = LakeCopy(lake, tmp_path)
    copy.refresh()
    lake.gets.clear()
    lake.publish(THU)
    versions = {file.key: file.version for file in lake.list_files("clean/")}
    assert copy.refresh() is Refresh.UPDATED
    assert copy.current is not None
    assert copy.current.through == THU
    changed = (PRICES, HISTORY_KEY, ACTIONS_KEY)
    assert sorted(lake.gets) == sorted((key, versions[key]) for key in changed)  # 2014 did not change
    assert Path(copy.current.locate(CLEAN_PRICES_KEY_TEMPLATE.format(year=2014))).exists()


@pytest.mark.parametrize("missing", ["actions", "history"])
def test_a_half_finished_update_is_not_used(
    missing: str, lake: Lake, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Prices come first and actions minutes later: in between, a split would look like a crash."""
    lake.publish(WED)
    copy = LakeCopy(lake, tmp_path)
    copy.refresh()
    lake.prices(THU)
    if missing == "actions":
        lake.history(THU)
    else:
        lake.actions(THU)
    assert copy.refresh() is Refresh.WAITING
    assert copy.current is not None
    assert copy.current.through == WED
    line = waiting_line(capsys.readouterr().out)
    assert missing in line
    assert "info" in line  # nothing is wrong: the job is still running
    lake.publish(THU)
    assert copy.refresh() is Refresh.UPDATED


@pytest.mark.parametrize("steps", [["prices"], ["prices", "history"]])
def test_a_rebuild_of_a_day_already_held_is_not_mixed_with_the_old_tables(
    steps: list[str], lake: Lake, tmp_path: Path
) -> None:
    """No date moves, but the ids can: old actions would then miss their company."""
    lake.publish(WED)
    copy = LakeCopy(lake, tmp_path)
    copy.refresh()
    before = copy.current
    lake.prices(WED, close=11.0)
    if "history" in steps:
        lake.history(WED, instrument="IN-B")
    assert copy.refresh() is Refresh.WAITING
    assert copy.current is before
    lake.history(WED, instrument="IN-B")
    lake.actions(WED)
    assert copy.refresh() is Refresh.UPDATED


def test_a_waiting_set_is_not_downloaded_again_and_again(lake: Lake, tmp_path: Path) -> None:
    lake.publish(WED)
    copy = LakeCopy(lake, tmp_path)
    copy.refresh()
    lake.prices(THU)
    copy.refresh()
    lake.gets.clear()
    assert copy.refresh() is Refresh.WAITING
    assert lake.gets == []


def test_waiting_with_a_copy_that_is_a_session_behind_is_a_warning(
    lake: Lake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lake.publish(WED)
    copy = LakeCopy(lake, tmp_path)
    copy.refresh()
    lake.prices(THU)
    monkeypatch.setattr(local_copy, "now", lambda: datetime(2015, 3, 5, 19, 0, tzinfo=UTC))  # Friday, 00:30 in India
    assert copy.refresh() is Refresh.WAITING
    assert "warning" in waiting_line(capsys.readouterr().out)


def test_an_empty_lake_leaves_no_copy_and_says_so(
    lake: Lake, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    copy = LakeCopy(lake, tmp_path)
    assert copy.refresh() is Refresh.WAITING
    assert copy.current is None
    line = waiting_line(capsys.readouterr().out)
    assert "warning" in line
    for name in ("history", "actions", "prices"):
        assert name in line


@pytest.mark.parametrize("missing", [PRICES, HISTORY_KEY, ACTIONS_KEY])
def test_a_lake_without_one_of_the_tables_leaves_no_copy(missing: str, lake: Lake, tmp_path: Path) -> None:
    lake.publish(WED)
    lake.delete(missing)
    copy = LakeCopy(lake, tmp_path)
    assert copy.refresh() is Refresh.WAITING
    assert copy.current is None


def test_actions_that_do_not_say_how_far_they_reach_are_not_trusted(lake: Lake, tmp_path: Path) -> None:
    lake.publish(WED)
    lake.put_bytes(ACTIONS_KEY, parquet([], ACTION_SCHEMA))
    assert LakeCopy(lake, tmp_path).refresh() is Refresh.WAITING


def test_a_failed_download_keeps_the_copy_and_leaves_nothing_behind(
    lake: Lake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lake.publish(WED)
    copy = LakeCopy(lake, tmp_path)
    copy.refresh()
    before = sorted(path.name for path in tmp_path.iterdir())
    lake.publish(THU)

    def refuse(*_: object, **__: object) -> bytes:
        raise AppError(ErrorCode.LAKE_UNAVAILABLE)

    monkeypatch.setattr(lake, "get_bytes", refuse)
    with pytest.raises(AppError):
        copy.refresh()
    assert copy.current is not None
    assert copy.current.through == WED
    assert sorted(path.name for path in tmp_path.iterdir()) == before


def test_a_stop_ends_a_download_after_the_file_it_is_on(lake: Lake, tmp_path: Path) -> None:
    lake.publish(WED)
    copy = LakeCopy(lake, tmp_path)
    copy.stop()
    with pytest.raises(StoppedError):
        copy.refresh()
    assert lake.gets == []
    assert list(tmp_path.iterdir()) == []


def test_years_before_the_adjusted_history_are_not_copied(lake: Lake, tmp_path: Path) -> None:
    lake.prices(date(2009, 3, 4))
    lake.publish(MON)
    copy = LakeCopy(lake, tmp_path)
    copy.refresh()
    assert copy.current is not None
    assert not Path(copy.current.locate(CLEAN_PRICES_KEY_TEMPLATE.format(year=2009))).exists()
