import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from pydantic import SecretStr

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.settings import Access, LakeSettings
from quant.lake.storage import R2Storage, make_client


def test_put_get_and_delete_round_trip(storage: R2Storage) -> None:
    storage.put_bytes("tmp/a.txt", b"hello")
    assert storage.get_bytes("tmp/a.txt") == b"hello"
    storage.delete("tmp/a.txt")
    assert list(storage.list_objects("tmp/")) == []


def test_total_size_sums_every_object_under_a_prefix(storage: R2Storage) -> None:
    storage.put_bytes("raw/x", b"12345")
    storage.put_bytes("raw/y", b"123")
    storage.put_bytes("tmp/z", b"1")
    assert storage.total_size("raw/") == 8
    assert storage.total_size() == 9


def test_each_call_logs_its_event_with_key_and_duration(storage: R2Storage, capsys: pytest.CaptureFixture[str]) -> None:
    storage.put_bytes("tmp/a.txt", b"hello")
    out = capsys.readouterr().out
    assert "lake.r2.put.succeeded" in out
    assert "tmp/a.txt" in out
    assert "durationMs" in out


class _Refusing:
    def put_object(self, **_: object) -> None:
        raise ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "PutObject")


class _Offline:
    def put_object(self, **_: object) -> None:
        raise EndpointConnectionError(endpoint_url="https://x.r2.cloudflarestorage.com")


def test_access_denied_maps_to_the_catalogue_code() -> None:
    with pytest.raises(AppError) as info:
        R2Storage(_Refusing(), "b").put_bytes("tmp/a", b"x")  # type: ignore[arg-type]
    assert info.value.code is ErrorCode.LAKE_ACCESS_DENIED


def test_network_failure_maps_to_unavailable() -> None:
    with pytest.raises(AppError) as info:
        R2Storage(_Offline(), "b").put_bytes("tmp/a", b"x")  # type: ignore[arg-type]
    assert info.value.code is ErrorCode.LAKE_UNAVAILABLE


def test_secrets_are_never_logged(storage: R2Storage, capsys: pytest.CaptureFixture[str]) -> None:
    storage.put_bytes("tmp/a", b"x")
    assert "secret" not in capsys.readouterr().out.lower()


class _ClientErrors:
    def __init__(self, code: str) -> None:
        self.code = code

    def _raise(self, **_: object) -> None:
        raise ClientError({"Error": {"Code": self.code, "Message": "x"}}, "Op")

    get_object = delete_object = _raise

    def get_paginator(self, _: str) -> "_ClientErrors":
        return self

    def paginate(self, **_: object) -> None:
        self._raise()


@pytest.mark.parametrize("call", ["get", "delete", "list"])
def test_every_operation_maps_errors(call: str) -> None:
    store = R2Storage(_ClientErrors("AccessDenied"), "b")  # type: ignore[arg-type]
    with pytest.raises(AppError) as info:
        if call == "get":
            store.get_bytes("k")
        elif call == "delete":
            store.delete("k")
        else:
            list(store.list_objects("p/"))
    assert info.value.code is ErrorCode.LAKE_ACCESS_DENIED


def test_client_points_at_the_account_endpoint() -> None:
    settings = LakeSettings(
        r2_account_id="acct",
        r2_bucket="b",
        r2_access_key_id="id",
        r2_secret_access_key=SecretStr("s"),
        _env_file=None,
    )
    client = make_client(settings, Access.WRITE)
    assert client.meta.endpoint_url == "https://acct.r2.cloudflarestorage.com"


def test_a_missing_key_is_not_found_and_names_the_r2_code(storage: R2Storage) -> None:
    with pytest.raises(AppError) as info:
        storage.get_bytes("raw/missing")
    assert info.value.code is ErrorCode.LAKE_NOT_FOUND
    assert "NoSuchKey" in info.value.detail


def test_storage_does_not_log_failures_itself(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(AppError):
        R2Storage(_Refusing(), "b").put_bytes("tmp/a", b"x")  # type: ignore[arg-type]
    assert "lake.r2.request.failed" not in capsys.readouterr().out


def test_create_only_refuses_to_overwrite(storage: R2Storage) -> None:
    storage.put_bytes("runs/x", b"1", overwrite=False)
    with pytest.raises(AppError) as info:
        storage.put_bytes("runs/x", b"2", overwrite=False)
    assert info.value.code is ErrorCode.LAKE_CONFLICT
    assert storage.get_bytes("runs/x") == b"1"


def test_a_missing_bucket_means_the_lake_is_not_configured_not_that_a_file_is_missing() -> None:
    with pytest.raises(AppError) as info:
        R2Storage(_ClientErrors("NoSuchBucket"), "b").get_bytes("tmp/a")  # type: ignore[arg-type]
    assert info.value.code is ErrorCode.LAKE_NOT_CONFIGURED


def test_the_version_of_an_object_changes_when_it_is_rewritten(storage: R2Storage) -> None:
    storage.put_bytes("clean/a", b"one")
    storage.put_bytes("clean/b", b"same")
    before = {file.key: file for file in storage.list_files("clean/")}
    storage.put_bytes("clean/a", b"longer")
    after = {file.key: file for file in storage.list_files("clean/")}
    assert before.keys() == after.keys() == {"clean/a", "clean/b"}
    assert before["clean/a"].version != after["clean/a"].version
    assert before["clean/b"].version == after["clean/b"].version
    assert (before["clean/a"].size, after["clean/a"].size) == (3, 6)
    assert after["clean/a"].written >= before["clean/a"].written


def test_reading_a_version_that_was_since_replaced_is_a_conflict(storage: R2Storage) -> None:
    storage.put_bytes("clean/a", b"one")
    version = next(iter(storage.list_files("clean/"))).version
    assert storage.get_bytes("clean/a", version=version) == b"one"
    storage.put_bytes("clean/a", b"two")
    with pytest.raises(AppError) as info:
        storage.get_bytes("clean/a", version=version)
    assert info.value.code is ErrorCode.LAKE_CONFLICT
    assert "replaced since it was listed" in info.value.detail


def test_an_account_id_that_makes_no_address_is_a_settings_problem() -> None:
    settings = LakeSettings(
        _env_file=None,
        r2_account_id="acc ount",
        r2_bucket="b",
        r2_read_access_key_id="id",
        r2_read_secret_access_key=SecretStr("secret"),
    )
    with pytest.raises(AppError) as info:
        make_client(settings, Access.READ)
    assert info.value.code is ErrorCode.LAKE_NOT_CONFIGURED
    assert "R2_ACCOUNT_ID" in info.value.detail
