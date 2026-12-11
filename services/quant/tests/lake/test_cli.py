import pytest

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake import cli
from quant.lake.constants import SIZE_STOP_BYTES, SIZE_WARN_BYTES
from quant.lake.settings import Access, LakeSettings
from tests.lake.test_connection import FakeStorage


class SizedStorage(FakeStorage):
    def __init__(self, size: int) -> None:
        super().__init__()
        self.size = size

    def total_size(self, prefix: str = "") -> int:
        return self.size


def factory(stores: dict[Access, object]):  # type: ignore[no-untyped-def]
    return lambda _settings, access: stores[access]


def settings() -> LakeSettings:
    return LakeSettings(_env_file=None)


def run(argv: list[str], stores: dict[Access, object]) -> int:
    return cli.main(argv, storage_factory=factory(stores), settings_factory=settings)


def test_both_keys_behaving_correctly_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    stores = {Access.READ: FakeStorage(read_only=True), Access.WRITE: FakeStorage()}
    assert run(["check-connection"], stores) == 0
    assert capsys.readouterr().out.count("lake.connection.check_passed") == 2


def test_a_read_key_that_can_write_fails_the_check(capsys: pytest.CaptureFixture[str]) -> None:
    stores = {Access.READ: FakeStorage(read_only=False)}
    assert run(["check-connection", "--access", "read"], stores) == 1
    assert "lake.connection.check_failed" in capsys.readouterr().out


def test_missing_settings_fail_with_the_variable_names(capsys: pytest.CaptureFixture[str]) -> None:
    def unconfigured(_settings: LakeSettings, _access: Access) -> FakeStorage:
        raise AppError(ErrorCode.LAKE_NOT_CONFIGURED, "Set R2_BUCKET in .env or the CI environment.")

    code = cli.main(["check-connection", "--access", "write"], storage_factory=unconfigured, settings_factory=settings)
    assert code == 1
    assert "R2_BUCKET" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("size", "expected_exit", "status"),
    [(1, 0, "ok"), (SIZE_WARN_BYTES, 0, "warn"), (SIZE_STOP_BYTES, 1, "stop")],
)
def test_size_reports_status_and_fails_only_at_the_stop_limit(
    size: int, expected_exit: int, status: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(["size"], {Access.READ: SizedStorage(size)}) == expected_exit
    out = capsys.readouterr().out
    assert "lake.size.measured" in out
    assert status in out
    if status == "stop":
        assert "error" in out


def test_a_failed_size_read_uses_its_own_event(capsys: pytest.CaptureFixture[str]) -> None:
    class Broken(SizedStorage):
        def total_size(self, prefix: str = "") -> int:
            raise AppError(ErrorCode.LAKE_UNAVAILABLE)

    assert run(["size"], {Access.READ: Broken(0)}) == 1
    out = capsys.readouterr().out
    assert "lake.size.failed" in out
    assert "LAKE_UNAVAILABLE" in out
