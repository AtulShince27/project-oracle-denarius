from hypothesis import given
from hypothesis import strategies as st

from quant.lake.constants import (
    FRESHNESS_BLOCK_SESSIONS,
    FRESHNESS_WARN_SESSIONS,
    SIZE_STOP_BYTES,
    SIZE_WARN_BYTES,
)
from quant.lake.guards import Freshness, SizeStatus, assess_freshness, assess_size

GB = 1024**3


def test_size_limits_match_rule_9() -> None:
    assert SIZE_WARN_BYTES == 7 * GB
    assert SIZE_STOP_BYTES == 9 * GB


def test_size_status_at_each_boundary() -> None:
    assert assess_size(0) is SizeStatus.OK
    assert assess_size(SIZE_WARN_BYTES - 1) is SizeStatus.OK
    assert assess_size(SIZE_WARN_BYTES) is SizeStatus.WARN
    assert assess_size(SIZE_STOP_BYTES - 1) is SizeStatus.WARN
    assert assess_size(SIZE_STOP_BYTES) is SizeStatus.STOP


@given(st.integers(min_value=0, max_value=20 * GB))
def test_size_status_never_gets_less_severe_as_size_grows(size: int) -> None:
    order = [SizeStatus.OK, SizeStatus.WARN, SizeStatus.STOP]
    assert order.index(assess_size(size)) <= order.index(assess_size(size + GB))


def test_freshness_thresholds_match_rule_9() -> None:
    assert FRESHNESS_WARN_SESSIONS == 1
    assert FRESHNESS_BLOCK_SESSIONS == 3


def test_freshness_for_each_number_of_missed_sessions() -> None:
    assert assess_freshness(0) is Freshness.FRESH
    assert assess_freshness(1) is Freshness.BEHIND
    assert assess_freshness(2) is Freshness.BEHIND
    assert assess_freshness(3) is Freshness.STALE
    assert assess_freshness(40) is Freshness.STALE
