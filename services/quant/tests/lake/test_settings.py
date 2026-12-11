import pytest
from pydantic import SecretStr

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.settings import Access, LakeSettings


def full() -> LakeSettings:
    return LakeSettings(
        r2_account_id="acct",
        r2_bucket="bucket",
        r2_access_key_id="write-id",
        r2_secret_access_key=SecretStr("write-secret"),
        r2_read_access_key_id="read-id",
        r2_read_secret_access_key=SecretStr("read-secret"),
        _env_file=None,
    )


def test_endpoint_is_built_from_the_account_id() -> None:
    assert full().endpoint == "https://acct.r2.cloudflarestorage.com"


def test_read_and_write_keys_stay_separate() -> None:
    s = full()
    assert s.credentials(Access.READ) == ("read-id", "read-secret")
    assert s.credentials(Access.WRITE) == ("write-id", "write-secret")


def test_missing_keys_name_the_variables_to_set() -> None:
    s = LakeSettings(r2_account_id="acct", r2_bucket="bucket", _env_file=None)
    with pytest.raises(AppError) as info:
        s.credentials(Access.READ)
    assert info.value.code is ErrorCode.LAKE_NOT_CONFIGURED
    assert "R2_READ_ACCESS_KEY_ID" in info.value.detail
    assert "R2_READ_SECRET_ACCESS_KEY" in info.value.detail


def test_secrets_never_appear_in_repr() -> None:
    assert "write-secret" not in repr(full())


def test_the_shared_env_file_is_looked_up_at_the_repository_root() -> None:
    from quant.lake.settings import REPO_ROOT

    assert (REPO_ROOT / "pnpm-workspace.yaml").is_file()
