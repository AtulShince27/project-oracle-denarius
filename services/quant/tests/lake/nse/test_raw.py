import hashlib
from datetime import date

import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.nse.constants import ZIP_MAGIC
from quant.lake.nse.raw import store_raw
from quant.lake.nse.urls import bhavcopy_file
from quant.lake.storage import R2Storage

DAY = date(2015, 3, 9)
ZIP = ZIP_MAGIC + b"made-up"  # not a real NSE file (rule 9)
OTHER_ZIP = ZIP_MAGIC + b"changed"


def test_stores_the_file_once_under_its_raw_key_and_reports_its_checksum(storage: R2Storage) -> None:
    file = bhavcopy_file(DAY)
    record = store_raw(storage, file, ZIP)
    assert record.key == file.raw_key
    assert record.sha256 == hashlib.sha256(ZIP).hexdigest()
    assert record.bytes == len(ZIP)
    assert record.url == file.url
    assert record.existed is False
    assert storage.get_bytes(file.raw_key) == ZIP


def test_storing_the_same_file_again_is_a_no_op(storage: R2Storage) -> None:
    file = bhavcopy_file(DAY)
    store_raw(storage, file, ZIP)
    again = store_raw(storage, file, ZIP)
    assert again.existed is True
    assert again.sha256 == hashlib.sha256(ZIP).hexdigest()


def test_a_different_file_for_a_stored_day_is_refused_not_overwritten(storage: R2Storage) -> None:
    file = bhavcopy_file(DAY)
    store_raw(storage, file, ZIP)
    with pytest.raises(AppError) as info:
        store_raw(storage, file, OTHER_ZIP)
    assert info.value.code is ErrorCode.LAKE_CONFLICT
    assert "checksum" in info.value.detail
    assert storage.get_bytes(file.raw_key) == ZIP


class _Offline:
    def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None:
        raise AppError(ErrorCode.LAKE_UNAVAILABLE)

    def get_bytes(self, key: str) -> bytes:
        raise AssertionError("must not read after a failed write")


def test_other_storage_failures_pass_through_unchanged() -> None:
    with pytest.raises(AppError) as info:
        store_raw(_Offline(), bhavcopy_file(DAY), ZIP)
    assert info.value.code is ErrorCode.LAKE_UNAVAILABLE


def test_a_file_that_is_not_a_zip_is_never_stored(storage: R2Storage) -> None:
    file = bhavcopy_file(DAY)
    with pytest.raises(AppError) as info:
        store_raw(storage, file, b"<html>blocked</html>")
    assert info.value.code is ErrorCode.NSE_BAD_RESPONSE
    assert list(storage.list_objects("raw/")) == []
