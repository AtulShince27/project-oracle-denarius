"""Checks on parsed NSE prices before they reach clean/ (plan: "Daily job and data checks").

A failing row is quarantined; the year fails only above QUARANTINE_FAIL_FRACTION (nse/clean.py).
A move above BIG_MOVE_FRACTION is not a failure: splits and bonuses cause them until
milestone 3 brings corporate actions, so they are only listed for review.
"""

from collections import Counter
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc

from quant.lake.nse.constants import BIG_MOVE_FRACTION
from quant.lake.quality import Check

BooleanColumn = Any  # a pyarrow boolean array or chunked array; the stubs cannot name the union simply
OTHER_PRICES = ("open", "high", "low", "last", "prev_close")
ZERO = pa.scalar(0.0)  # pyarrow scalars, so the comparisons are typed
ONE = pa.scalar(1.0)


def _duplicates(table: pa.Table) -> BooleanColumn:
    keys = list(zip(*(table.column(c).to_pylist() for c in ("date", "symbol", "series")), strict=True))
    seen = Counter(keys)
    return pa.array([seen[key] > 1 for key in keys], pa.bool_())


def _fill(condition: BooleanColumn, value: bool) -> BooleanColumn:
    """pc.fill_null, typed loosely: the stubs cannot express a boolean array filled with a bool."""
    filled: BooleanColumn = pc.fill_null(condition, value)
    return filled


def _close_missing_or_not_positive(table: pa.Table) -> BooleanColumn:
    return _fill(pc.less_equal(table.column("close"), ZERO), True)


def _present(condition: BooleanColumn) -> BooleanColumn:
    """A comparison involving a missing price cannot fail: missing prices are judged elsewhere."""
    return _fill(condition, False)


def _price_not_positive(table: pa.Table) -> BooleanColumn:
    masks = [_present(pc.less_equal(table.column(name), ZERO)) for name in OTHER_PRICES]
    result = masks[0]
    for mask in masks[1:]:
        result = pc.or_(result, mask)
    return result


def _out_of_order(table: pa.Table) -> BooleanColumn:
    low, high = table.column("low"), table.column("high")
    result = _present(pc.greater(low, high))
    for price in ("open", "close"):
        column = table.column(price)
        result = pc.or_(result, _present(pc.greater(low, column)))
        result = pc.or_(result, _present(pc.less(high, column)))
    return result


PRICE_CHECKS = (
    Check("duplicate_row", _duplicates),
    Check("close_missing_or_not_positive", _close_missing_or_not_positive),
    Check("price_not_positive", _price_not_positive),
    Check("low_high_out_of_order", _out_of_order),
)


def big_moves(table: pa.Table) -> pa.Table:
    """Rows whose close moved more than BIG_MOVE_FRACTION from the previous close."""
    previous = table.column("prev_close")
    usable = _present(pc.greater(previous, ZERO))
    ratio = pc.divide(table.column("close"), pc.if_else(usable, previous, ONE))
    moved = pc.greater(pc.abs(pc.subtract(ratio, ONE)), pa.scalar(BIG_MOVE_FRACTION))
    keep: BooleanColumn = pc.and_(usable, _present(moved))
    return table.filter(keep)
