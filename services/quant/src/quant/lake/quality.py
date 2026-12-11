"""Data checks: each returns which rows fail; failing rows go to quarantine."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import pyarrow as pa

# A check returns one value per row: True = the row fails. A null means the check
# could not decide, and unknown data never passes.
# Quoted: pyarrow classes are generic only to the type checker, not at runtime.
FailureMask = Callable[[pa.Table], "pa.ChunkedArray[pa.BooleanScalar] | pa.Array[pa.BooleanScalar]"]


@dataclass(frozen=True)
class Check:
    name: str
    failing: FailureMask


@dataclass(frozen=True)
class CheckOutcome:
    passed: pa.Table
    failed: pa.Table
    failed_by_check: dict[str, int]


def apply_checks(table: pa.Table, checks: Sequence[Check]) -> CheckOutcome:
    """Split `table` into rows that pass every check and rows that fail any.

    Masks are combined as Python booleans: simple and exactly typed at daily-file
    sizes. Switch to pyarrow.compute if a backfill makes this a bottleneck.
    """
    counts: dict[str, int] = {}
    any_failed = [False] * table.num_rows
    for check in checks:
        mask = [value is not False for value in check.failing(table).to_pylist()]
        counts[check.name] = sum(mask)
        any_failed = [a or b for a, b in zip(any_failed, mask, strict=True)]
    keep = pa.array([not failed for failed in any_failed], pa.bool_())
    return CheckOutcome(table.filter(keep), table.filter(pa.array(any_failed, pa.bool_())), counts)
