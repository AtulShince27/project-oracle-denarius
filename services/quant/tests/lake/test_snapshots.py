import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.snapshots import snapshot
from quant.lake.storage import R2Storage


def test_nothing_to_snapshot_yet_returns_none(storage: R2Storage) -> None:
    assert snapshot(storage, "clean/x.parquet", "run1") is None


def test_a_snapshot_copies_the_current_file_under_its_run(storage: R2Storage) -> None:
    storage.put_bytes("clean/x.parquet", b"v1")
    assert snapshot(storage, "clean/x.parquet", "run1") == "snapshots/run1/clean/x.parquet"
    assert storage.get_bytes("snapshots/run1/clean/x.parquet") == b"v1"


class Offline:
    def get_bytes(self, key: str) -> bytes:
        raise AppError(ErrorCode.LAKE_UNAVAILABLE)


def test_a_lake_that_cannot_be_read_is_an_error_not_an_empty_snapshot() -> None:
    with pytest.raises(AppError) as info:
        snapshot(Offline(), "clean/x.parquet", "run1")  # type: ignore[arg-type]
    assert info.value.code is ErrorCode.LAKE_UNAVAILABLE


def test_pruning_never_deletes_the_run_being_written(storage: R2Storage) -> None:
    from quant.lake.constants import SNAPSHOTS_KEPT
    from quant.lake.snapshots import prune

    for i in range(SNAPSHOTS_KEPT + 1):
        storage.put_bytes(f"snapshots/2026121{i}T000000Z-r/clean/x.parquet", b"v")
    storage.put_bytes("snapshots/20200101T000000Z-current/clean/y.parquet", b"v")
    prune(storage, keep="20200101T000000Z-current")
    runs = {key.split("/")[1] for key, _ in storage.list_objects("snapshots/")}
    assert "20200101T000000Z-current" in runs
