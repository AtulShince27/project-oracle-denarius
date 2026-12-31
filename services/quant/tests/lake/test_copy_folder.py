"""The copies on disk: what a restart trusts, what a refresh repairs and what is deleted."""

import os
import shutil
from datetime import date
from pathlib import Path

import pytest

from quant.lake.local_copy import LakeCopy, Refresh
from quant.lake.nse.constants import CLEAN_PRICES_KEY_TEMPLATE
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.storage import R2Storage
from tests.lake.copied_lake import MON, PRICES, THU, WED, Lake

OLD_YEAR = CLEAN_PRICES_KEY_TEMPLATE.format(year=2014)


@pytest.fixture
def lake(storage: R2Storage) -> Lake:
    lake = Lake(storage)
    lake.prices(date(2014, 3, 4))
    return lake


def days(lake: Lake, folder: Path, *sessions: date) -> tuple[LakeCopy, list[Path]]:
    """A copy refreshed after each session, and the folder each refresh left as the current one."""
    copy = LakeCopy(lake, folder)
    roots = []
    for day in sessions:
        lake.publish(day)
        assert copy.refresh() is Refresh.UPDATED
        assert copy.current is not None
        roots.append(copy.current.root)
    return copy, roots


def test_a_restart_uses_the_newest_copy_on_disk(lake: Lake, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _, roots = days(lake, tmp_path, WED, THU)
    again = LakeCopy(lake, tmp_path)
    assert again.current is not None
    assert (again.current.root, again.current.through) == (roots[1], THU)
    assert "lake.copy.opened" in capsys.readouterr().out
    assert again.refresh() is Refresh.UNCHANGED


def damage_manifest(root: Path) -> None:
    (root / "copy.json").write_text("{ cut off")


def remove_a_file(root: Path) -> None:
    (root / HISTORY_KEY).unlink()


def empty_a_file(root: Path) -> None:
    """What a power cut can leave: the name is there, the contents are not."""
    (root / OLD_YEAR).write_bytes(b"")


@pytest.mark.parametrize("damage", [damage_manifest, remove_a_file, empty_a_file])
def test_a_restart_does_not_trust_a_damaged_copy(
    damage: object, lake: Lake, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, roots = days(lake, tmp_path, WED)
    damage(roots[0])  # type: ignore[operator]
    again = LakeCopy(lake, tmp_path)
    assert again.current is None
    assert "lake.copy.unreadable" in capsys.readouterr().out
    assert again.refresh() is Refresh.UPDATED
    assert again.current is not None
    assert Path(again.current.locate(OLD_YEAR)).read_bytes() == lake.get_bytes(OLD_YEAR)


@pytest.mark.parametrize("damage", [remove_a_file, empty_a_file, shutil.rmtree])
def test_a_copy_damaged_while_running_is_repaired(
    damage: object, lake: Lake, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    copy, roots = days(lake, tmp_path, WED)
    damage(roots[0])  # type: ignore[operator]
    assert copy.refresh() is Refresh.UPDATED
    assert "lake.copy.unreadable" in capsys.readouterr().out
    assert copy.current is not None
    for key in (OLD_YEAR, PRICES, HISTORY_KEY):
        assert Path(copy.current.locate(key)).read_bytes() == lake.get_bytes(key)


def test_a_disk_without_hard_links_gets_plain_copies(
    lake: Lake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> None:
        raise OSError("not supported")

    monkeypatch.setattr(os, "link", refuse)
    copy, _ = days(lake, tmp_path, WED, THU)
    assert copy.current is not None
    assert Path(copy.current.locate(OLD_YEAR)).read_bytes() == lake.get_bytes(OLD_YEAR)
    assert [key for key, _ in lake.gets].count(OLD_YEAR) == 2  # the first copy, and this test's own read


def test_the_copy_before_stays_for_queries_still_reading_it(lake: Lake, tmp_path: Path) -> None:
    _, roots = days(lake, tmp_path, WED, THU, MON)
    assert [root.exists() for root in roots] == [False, True, True]


def test_the_copy_in_use_stays_even_when_a_newer_damaged_one_is_on_disk(lake: Lake, tmp_path: Path) -> None:
    _, roots = days(lake, tmp_path, WED, THU)
    damage_manifest(roots[1])
    again = LakeCopy(lake, tmp_path)
    assert again.current is not None
    assert again.current.root == roots[0]
    lake.publish(MON)
    again.refresh()
    assert again.current.root.exists()
    assert [root.exists() for root in roots] == [True, False]


def test_only_our_own_folders_are_deleted(lake: Lake, tmp_path: Path) -> None:
    mine = [tmp_path / name for name in ("my-notes", "copy-of-something")]
    left = tmp_path / "incoming-0123abcd"  # a download a crash cut short
    for folder in (*mine, left):
        folder.mkdir()
    days(lake, tmp_path, WED, THU, MON)
    assert all(folder.exists() for folder in mine)
    assert not left.exists()
