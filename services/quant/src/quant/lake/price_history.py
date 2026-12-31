"""One share's adjusted price history from the local copy of the lake, with how fresh it is."""

import time
from dataclasses import dataclass
from datetime import UTC, date, datetime

import duckdb

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.calendars import missed_sessions
from quant.lake.constants import INDIA_UPDATE_GRACE, Market
from quant.lake.duck import quote
from quant.lake.guards import Freshness, assess_freshness
from quant.lake.local_copy import Copy
from quant.lake.nse.constants import ACTION_SERIES
from quant.lake.nse.instrument_table import HISTORY_KEY
from quant.lake.research import create_views
from quant.logs import get_logger
from quant.timing import elapsed_ms

SOURCE = "lake"

# The company that holds the ticker now, or held it last: a ticker can pass to another company.
HOLDER_SQL = """
SELECT instrument_id FROM read_parquet({history})
WHERE symbol = ? AND (series IS NULL OR list_contains(?, series))
ORDER BY valid_to DESC, series NULLS FIRST LIMIT 1
"""

# Only the newest spell: prices before a long absence or a capital reduction do not compare (`research.py`).
BARS_SQL = """
SELECT date, symbol, adj_open, adj_high, adj_low, adj_close, adj_volume, total_return_close
FROM in_prices WHERE instrument_id = ?
QUALIFY spell = max(spell) OVER ()
ORDER BY date
"""


@dataclass(frozen=True)
class Bar:
    """One day in today's shares; `total_return_close` also counts dividends as reinvested."""

    date: date
    symbol: str
    open: float | None
    high: float | None
    low: float | None
    close: float
    volume: float | None
    total_return_close: float


@dataclass(frozen=True)
class PriceHistory:
    symbol: str  # the ticker the company trades under now, whichever of its tickers was asked for
    instrument_id: str
    as_of: date
    missed: int
    freshness: Freshness
    bars: list[Bar]


def now() -> datetime:
    return datetime.now(UTC)


def read_history(copy: Copy, symbol: str, first: date | None = None) -> PriceHistory:
    """The bars of the company behind `symbol`, from `first`; SYMBOL_NOT_IN_LAKE if it has none."""
    started = time.perf_counter()
    with duckdb.connect() as con:
        create_views(con, copy.locate)
        history = quote(copy.locate(HISTORY_KEY))
        holder = con.execute(HOLDER_SQL.format(history=history), [symbol, sorted(ACTION_SERIES)]).fetchone()
        bars = [Bar(*row) for row in con.execute(BARS_SQL, [holder[0]]).fetchall()] if holder else []
    if holder is None or not bars:
        raise AppError(ErrorCode.SYMBOL_NOT_IN_LAKE, f"The lake has no NSE share prices for '{symbol}'.")
    missed = missed_sessions(Market.INDIA, copy.through, now() - INDIA_UPDATE_GRACE)
    found = PriceHistory(
        symbol=bars[-1].symbol,
        instrument_id=holder[0],
        as_of=copy.through,
        missed=missed,
        freshness=assess_freshness(missed),
        bars=[bar for bar in bars if first is None or bar.date >= first],
    )
    get_logger().info(
        LogEvent.PRICES_READ,
        msg=f"{symbol}: {len(found.bars)} days to {copy.through} ({found.freshness})",
        **{
            LogField.SYMBOL: symbol,
            LogField.SOURCE: SOURCE,
            LogField.ROWS: len(found.bars),
            LogField.DAY: copy.through.isoformat(),
            LogField.DURATION_MS: elapsed_ms(started),
        },
    )
    return found
