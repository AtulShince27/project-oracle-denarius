"""Proves each R2 key does exactly what rule 9 says: read-only can read, the job key can write."""

from dataclasses import dataclass, field
from typing import Protocol

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.constants import PROBE_BODY, PROBE_KEY_TEMPLATE, Prefix


class Store(Protocol):
    def list_objects(self, prefix: str = "") -> object: ...
    def put_bytes(self, key: str, data: bytes) -> None: ...
    def get_bytes(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


@dataclass
class CheckResult:
    access: str
    problems: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.problems


def check_read_key(store: Store, run_id: str) -> CheckResult:
    result = CheckResult("read")
    try:
        list(store.list_objects(Prefix.RUNS))  # type: ignore[call-overload]
    except AppError as err:
        result.problems.append(f"cannot list: {err.code.value}")
        return result
    try:
        # Expected to be refused: a read-only key must not be able to write.
        store.put_bytes(PROBE_KEY_TEMPLATE.format(run_id=run_id), PROBE_BODY)
    except AppError as err:
        if err.code is not ErrorCode.LAKE_ACCESS_DENIED:
            result.problems.append(f"write probe failed oddly: {err.code.value}")
        return result
    result.problems.append("read-only key can write; recreate it as Object Read only")
    return result


def check_write_key(store: Store, run_id: str) -> CheckResult:
    result = CheckResult("write")
    key = PROBE_KEY_TEMPLATE.format(run_id=run_id)
    try:
        store.put_bytes(key, PROBE_BODY)
        if store.get_bytes(key) != PROBE_BODY:
            result.problems.append("probe read back different bytes")
        store.delete(key)
    except AppError as err:
        result.problems.append(f"{err.code.value}: {err.detail}")
    return result
