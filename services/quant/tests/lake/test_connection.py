from dataclasses import dataclass, field

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.connection import check_read_key, check_write_key


@dataclass
class FakeStorage:
    """Records calls; refuses writes when read_only, like an Object Read only token."""

    read_only: bool = False
    objects: dict[str, bytes] = field(default_factory=dict)

    def list_objects(self, prefix: str = "") -> list[tuple[str, int]]:
        return [(k, len(v)) for k, v in self.objects.items() if k.startswith(prefix)]

    def put_bytes(self, key: str, data: bytes) -> None:
        if self.read_only:
            raise AppError(ErrorCode.LAKE_ACCESS_DENIED)
        self.objects[key] = data

    def get_bytes(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str) -> None:
        if self.read_only:
            raise AppError(ErrorCode.LAKE_ACCESS_DENIED)
        del self.objects[key]


def test_read_key_passes_when_it_can_list_and_is_refused_writes() -> None:
    result = check_read_key(FakeStorage(read_only=True), run_id="r1")
    assert result.passed, result.problems


def test_read_key_fails_if_it_can_write() -> None:
    result = check_read_key(FakeStorage(read_only=False), run_id="r1")
    assert not result.passed
    assert "can write" in result.problems[0]


def test_write_key_round_trips_a_probe_and_leaves_nothing_behind() -> None:
    store = FakeStorage()
    result = check_write_key(store, run_id="r1")
    assert result.passed, result.problems
    assert store.objects == {}


def test_write_key_fails_cleanly_when_writes_are_refused() -> None:
    result = check_write_key(FakeStorage(read_only=True), run_id="r1")
    assert not result.passed
    assert "LAKE_ACCESS_DENIED" in result.problems[0]


class ListFails(FakeStorage):
    def list_objects(self, prefix: str = "") -> list[tuple[str, int]]:
        raise AppError(ErrorCode.LAKE_UNAVAILABLE)


class OddWriteError(FakeStorage):
    def put_bytes(self, key: str, data: bytes) -> None:
        raise AppError(ErrorCode.LAKE_UNAVAILABLE)


class Corrupts(FakeStorage):
    def get_bytes(self, key: str) -> bytes:
        return b"something else"


def test_read_key_reports_when_it_cannot_list() -> None:
    result = check_read_key(ListFails(), run_id="r1")
    assert result.problems == ["cannot list: LAKE_UNAVAILABLE"]


def test_read_key_reports_a_write_probe_that_fails_for_another_reason() -> None:
    result = check_read_key(OddWriteError(), run_id="r1")
    assert result.problems == ["write probe failed oddly: LAKE_UNAVAILABLE"]


def test_write_key_reports_a_probe_that_reads_back_wrong() -> None:
    result = check_write_key(Corrupts(), run_id="r1")
    assert result.problems == ["probe read back different bytes"]
