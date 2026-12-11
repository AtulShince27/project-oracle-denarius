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
