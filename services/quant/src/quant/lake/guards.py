"""Freshness and storage-size verdicts (engineering standards, rule 9)."""

from enum import StrEnum

from quant.lake.constants import (
    FRESHNESS_BLOCK_SESSIONS,
    FRESHNESS_WARN_SESSIONS,
    SIZE_STOP_BYTES,
    SIZE_WARN_BYTES,
)


class SizeStatus(StrEnum):
    OK = "ok"
    WARN = "warn"
    STOP = "stop"


class Freshness(StrEnum):
    FRESH = "fresh"
    BEHIND = "behind"  # the app shows a banner with the as-of date
    STALE = "stale"  # the app hides timing signals and alerts


def assess_size(total_bytes: int) -> SizeStatus:
    if total_bytes >= SIZE_STOP_BYTES:
        return SizeStatus.STOP
    if total_bytes >= SIZE_WARN_BYTES:
        return SizeStatus.WARN
    return SizeStatus.OK


def assess_freshness(missed: int) -> Freshness:
    if missed >= FRESHNESS_BLOCK_SESSIONS:
        return Freshness.STALE
    if missed >= FRESHNESS_WARN_SESSIONS:
        return Freshness.BEHIND
    return Freshness.FRESH
