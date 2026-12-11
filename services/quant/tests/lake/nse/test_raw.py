import hashlib
from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.raw import store_raw
from quant.lake.nse.urls import bhavcopy_file
from quant.lake.storage import R2Storage

DAY = date(2015, 3, 9)


def test_stores_the_file_once_under_its_raw_key_and_reports_its_checksum(storage: R2Storage) -> None:
    file = bhavcopy_file(DAY)
    record = store_raw(storage, file, b"zip")
    assert record.key == file.raw_key
    assert record.sha256 == hashlib.sha256(b"zip").hexdigest()
    assert record.bytes == 3
    assert record.url == file.url
    assert record.existed is False
    assert storage.get_bytes(file.raw_key) == b"zip"


def test_storing_the_same_file_again_is_a_no_op(storage: R2Storage) -> None:
    file = bhavcopy_file(DAY)
    store_raw(storage, file, b"zip")
    again = store_raw(storage, file, b"zip")
    assert again.existed is True
    assert again.sha256 == hashlib.sha256(b"zip").hexdigest()


def test_a_different_file_for_a_stored_day_is_refused_not_overwritten(storage: R2Storage) -> None:
    file = bhavcopy_file(DAY)
    store_raw(storage, file, b"zip")
    with pytest.raises(AppError) as info:
        store_raw(storage, file, b"changed")
    assert info.value.code is ErrorCode.LAKE_CONFLICT
    assert "checksum" in info.value.detail
    assert storage.get_bytes(file.raw_key) == b"zip"


class _Offline:
    def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None:
        raise AppError(ErrorCode.LAKE_UNAVAILABLE)

    def get_bytes(self, key: str) -> bytes:
        raise AssertionError("must not read after a failed write")


def test_other_storage_failures_pass_through_unchanged() -> None:
    with pytest.raises(AppError) as info:
        store_raw(_Offline(), bhavcopy_file(DAY), b"zip")
    assert info.value.code is ErrorCode.LAKE_UNAVAILABLE
