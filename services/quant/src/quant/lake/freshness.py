"""How many sessions a market's prices are behind, once the nightly job has had its time."""

from datetime import UTC, date, datetime

from quant.lake.calendars import missed_sessions
from quant.lake.constants import INDIA_UPDATE_GRACE, Market
from quant.lake.guards import Freshness, assess_freshness


def now() -> datetime:
    return datetime.now(UTC)


def india_freshness(through: date) -> tuple[int, Freshness]:
    """Missed sessions, and the verdict on them, for Indian prices that reach `through`."""
    missed = missed_sessions(Market.INDIA, through, now() - INDIA_UPDATE_GRACE)
    return missed, assess_freshness(missed)
