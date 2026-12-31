"""The quant service's local copy of the lake: complete sets only, and only what changed is fetched."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.local_copy import LakeCopy, Refresh
from quant.lake.nse.action_table import ACTION_SCHEMA, THROUGH
from quant.lake.nse.constants import ACTIONS_KEY, CLEAN_PRICES_KEY_TEMPLATE
from quant.lake.nse.instrument_table import HISTORY_KEY, HISTORY_SCHEMA
from quant.lake.nse.parse import PRICE_SCHEMA
from quant.lake.storage import R2Storage
from tests.lake.research_lake import parquet

WED, THU = date(2015, 3, 4), date(2015, 3, 5)
PRICES = CLEAN_PRICES_KEY_TEMPLATE.format(year=2015)


def put(store: R2Storage, key: str, rows: list[dict[str, Any]], schema: pa.Schema) -> None:
    store.put_bytes(key, parquet(rows, schema))


def put_prices(store: R2Storage, day: date, *, close: float = 10.0) -> None:
    store.put_bytes(
        CLEAN_PRICES_KEY_TEMPLATE.format(year=day.year),
        parquet([dict(date=day, symbol="ABC", series="EQ", close=close)], PRICE_SCHEMA),
    )


def put_history(store: R2Storage, day: date) -> None:
    put(store, HISTORY_KEY, [dict(instrument_id="IN-A", symbol="ABC", valid_from=WED, valid_to=day)], HISTORY_SCHEMA)


def put_actions(store: R2Storage, day: date) -> None:
    put(store, ACTIONS_KEY, [], ACTION_SCHEMA.with_metadata({THROUGH: day.isoformat()}))


def publish(store: R2Storage, day: date) -> None:
    """What the nightly job leaves behind once it has finished `day`."""
    put_prices(store, day)
    put_history(store, day)
    put_actions(store, day)


def fetched(output: str) -> list[str]:
    return [line for line in output.splitlines() if "lake.r2.get.succeeded" in line]


def test_the_first_refresh_brings_a_complete_copy(storage: R2Storage, tmp_path: Path) -> None:
    publish(storage, WED)
    copy = LakeCopy(storage, tmp_path)
    assert copy.current is None
    assert copy.refresh() is Refresh.UPDATED
    assert copy.current is not None
    assert copy.current.through == WED
    for key in (PRICES, HISTORY_KEY, ACTIONS_KEY):
        assert Path(copy.current.locate(key)).read_bytes() == storage.get_bytes(key)


def test_nothing_is_fetched_when_nothing_changed(
    storage: R2Storage, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    publish(storage, WED)
    copy = LakeCopy(storage, tmp_path)
    copy.refresh()
    before = copy.current
    capsys.readouterr()
    assert copy.refresh() is Refresh.UNCHANGED
    assert copy.current is before
    assert fetched(capsys.readouterr().out) == []


def test_only_changed_files_are_fetched_again(
    storage: R2Storage, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    put_prices(storage, date(2014, 3, 4))
    publish(storage, WED)
    copy = LakeCopy(storage, tmp_path)
    copy.refresh()
    capsys.readouterr()
    publish(storage, THU)
    assert copy.refresh() is Refresh.UPDATED
    assert copy.current is not None
    assert copy.current.through == THU
    assert len(fetched(capsys.readouterr().out)) == 3  # 2014 did not change
    assert Path(copy.current.locate(CLEAN_PRICES_KEY_TEMPLATE.format(year=2014))).exists()


@pytest.mark.parametrize("missing", ["actions", "history"])
def test_a_half_finished_update_is_not_used(
    missing: str, storage: R2Storage, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Prices come first and actions minutes later: in between, a split would look like a crash."""
    publish(storage, WED)
    copy = LakeCopy(storage, tmp_path)
    copy.refresh()
    put_prices(storage, THU)
    if missing == "actions":
        put_history(storage, THU)
    else:
        put_actions(storage, THU)
    assert copy.refresh() is Refresh.WAITING
    assert copy.current is not None
    assert copy.current.through == WED
    out = capsys.readouterr().out
    assert "lake.copy.waiting" in out
    assert missing in out
    publish(storage, THU)
    assert copy.refresh() is Refresh.UPDATED


def test_a_waiting_set_is_not_downloaded_again_and_again(
    storage: R2Storage, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    publish(storage, WED)
    copy = LakeCopy(storage, tmp_path)
    copy.refresh()
    put_prices(storage, THU)
    copy.refresh()
    capsys.readouterr()
    assert copy.refresh() is Refresh.WAITING
    assert fetched(capsys.readouterr().out) == []


def test_an_empty_lake_leaves_no_copy(storage: R2Storage, tmp_path: Path) -> None:
    copy = LakeCopy(storage, tmp_path)
    assert copy.refresh() is Refresh.WAITING
    assert copy.current is None


@pytest.mark.parametrize("missing", [PRICES, HISTORY_KEY, ACTIONS_KEY])
def test_a_lake_without_one_of_the_tables_leaves_no_copy(missing: str, storage: R2Storage, tmp_path: Path) -> None:
    publish(storage, WED)
    storage.delete(missing)
    copy = LakeCopy(storage, tmp_path)
    assert copy.refresh() is Refresh.WAITING
    assert copy.current is None


def test_actions_that_do_not_say_how_far_they_reach_are_not_trusted(storage: R2Storage, tmp_path: Path) -> None:
    publish(storage, WED)
    put(storage, ACTIONS_KEY, [], ACTION_SCHEMA)
    assert LakeCopy(storage, tmp_path).refresh() is Refresh.WAITING


def test_a_restart_uses_the_copy_already_on_disk(storage: R2Storage, tmp_path: Path) -> None:
    publish(storage, WED)
    LakeCopy(storage, tmp_path).refresh()
    again = LakeCopy(storage, tmp_path)
    assert again.current is not None
    assert again.current.through == WED
    assert again.refresh() is Refresh.UNCHANGED


def test_a_restart_ignores_a_copy_it_cannot_read(
    storage: R2Storage, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    publish(storage, WED)
    first = LakeCopy(storage, tmp_path)
    first.refresh()
    assert first.current is not None
    (first.current.root / "copy.json").write_text("{ cut off")
    again = LakeCopy(storage, tmp_path)
    assert again.current is None
    assert "lake.copy.unreadable" in capsys.readouterr().out
    assert again.refresh() is Refresh.UPDATED


def test_a_restart_ignores_a_copy_with_a_file_gone(storage: R2Storage, tmp_path: Path) -> None:
    publish(storage, WED)
    first = LakeCopy(storage, tmp_path)
    first.refresh()
    assert first.current is not None
    Path(first.current.locate(HISTORY_KEY)).unlink()
    assert LakeCopy(storage, tmp_path).current is None


def test_the_copy_before_stays_for_queries_still_reading_it(storage: R2Storage, tmp_path: Path) -> None:
    copy = LakeCopy(storage, tmp_path)
    roots = []
    for day in (WED, THU, date(2015, 3, 9)):
        publish(storage, day)
        copy.refresh()
        assert copy.current is not None
        roots.append(copy.current.root)
    assert [root.exists() for root in roots] == [False, True, True]


def test_other_folders_beside_the_copies_are_left_alone(storage: R2Storage, tmp_path: Path) -> None:
    keep = tmp_path / "my-notes"
    keep.mkdir()
    copy = LakeCopy(storage, tmp_path)
    for day in (WED, THU, date(2015, 3, 9)):
        publish(storage, day)
        copy.refresh()
    assert keep.exists()


def test_a_failed_download_keeps_the_copy_and_leaves_nothing_behind(
    storage: R2Storage, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(storage, WED)
    copy = LakeCopy(storage, tmp_path)
    copy.refresh()
    before = sorted(path.name for path in tmp_path.iterdir())
    publish(storage, THU)

    def refuse(*_: object, **__: object) -> bytes:
        raise AppError(ErrorCode.LAKE_UNAVAILABLE)

    monkeypatch.setattr(storage, "get_bytes", refuse)
    with pytest.raises(AppError):
        copy.refresh()
    assert copy.current is not None
    assert copy.current.through == WED
    assert sorted(path.name for path in tmp_path.iterdir()) == before


def test_a_half_download_from_a_crash_is_cleared(storage: R2Storage, tmp_path: Path) -> None:
    publish(storage, WED)
    left = tmp_path / "incoming-0123abcd"
    left.mkdir()
    LakeCopy(storage, tmp_path).refresh()
    assert not left.exists()


def test_the_copy_remembers_the_versions_it_holds(storage: R2Storage, tmp_path: Path) -> None:
    publish(storage, WED)
    copy = LakeCopy(storage, tmp_path)
    copy.refresh()
    assert copy.current is not None
    saved = json.loads((copy.current.root / "copy.json").read_text())
    assert saved["through"] == "2015-03-04"
    assert saved["versions"] == dict(storage.list_versions("clean/"))


def test_years_before_the_adjusted_history_are_not_copied(storage: R2Storage, tmp_path: Path) -> None:
    put_prices(storage, date(2009, 3, 4))
    publish(storage, WED)
    copy = LakeCopy(storage, tmp_path)
    copy.refresh()
    assert copy.current is not None
    assert not Path(copy.current.locate(CLEAN_PRICES_KEY_TEMPLATE.format(year=2009))).exists()
