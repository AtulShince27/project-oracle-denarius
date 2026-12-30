"""Adjusted Indian share prices, worked out when read: the `in_prices` view for research and backtests.

One row per company and trading day from 2010, across renames. Nothing extra is stored: the
view joins clean prices to the instruments history and the corporate actions, so it is always
in step with them. Plan: milestone 3, task 3.

- `total_ret`: the day's return with splits, bonuses, consolidations, rights, demergers and
  dividends all accounted for. Use it for models, backtests and results.
- `ret`: the same without dividends, so a large special dividend still shows as a fall.
- `adj_*` and `total_return_close`: prices in today's shares, for charts and indicators. A later
  action rescales every earlier level, so levels hold knowledge of the future; returns do not.
- `spell`: goes up by one when a company comes back after a long absence, or cuts its capital so
  that its old shares have no fixed worth in new ones. There is no return across the break, and
  an indicator should not look across it either.

An action counts at the first trade on or after its ex-date, measured from our own last close.
NSE finds a demerged company's new price at the open of the ex-date, so the fall from the last
close to that open is the value handed to shareholders (owner's decision 2, 2026-12-13: use
NSE's adjustment). Where the price then still moved by more than NSE's widest daily band, the
open had not found it, and the close is used. Other handouts whose worth nobody published are
measured the same way: bonus debentures or preference shares, and rights with an unknown price.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import duckdb

from quant.lake.duck import quote
from quant.lake.nse.constants import (
    ACTION_SERIES,
    ACTIONS_KEY,
    ADJUSTED_FROM,
    CLEAN_PRICES_GLOB,
    DAILY_BAND,
    ENTITLEMENT_SYMBOL,
    JUMP_DOWN,
    JUMP_MIN_RUPEES,
    JUMP_UP,
    SHARE_SERIES,
    SPELL_MAX_DAYS_AWAY,
)
from quant.lake.nse.instrument_table import HISTORY_KEY

PRICES_VIEW = "in_prices"
SHARES_VIEW = "in_shares"

# {prices}, {history} and {actions} are file locations; the rest comes from constants.
SHARES_SQL = """
CREATE OR REPLACE VIEW in_shares AS
SELECT h.instrument_id, p.date, p.symbol, p.series, p.open, p.high, p.low, p.close, p.volume
FROM read_parquet({prices}) p
JOIN read_parquet({history}) h
  ON p.symbol = h.symbol
 AND p.date BETWEEN h.valid_from AND h.valid_to
 AND (h.isin IS NULL OR p.isin IS NULL OR p.isin = h.isin)
 AND (CASE WHEN h.series IS NULL THEN p.series IN ({share_series}) ELSE p.series = h.series END)
WHERE p.date >= DATE {start} AND p.series IN ({series}) AND NOT regexp_matches(p.symbol, {entitlement})
QUALIFY row_number() OVER (PARTITION BY h.instrument_id, p.date ORDER BY p.volume DESC, p.series) = 1
"""

# Each action lands on the first trading day on or after its ex-date.
EVENTS_SQL = """
CREATE OR REPLACE VIEW in_events AS
WITH days AS (
  SELECT instrument_id, date, lag(close) OVER (PARTITION BY instrument_id ORDER BY date) AS prev_close
  FROM in_shares
), placed AS (
  SELECT a.*, d.date, d.prev_close
  FROM read_parquet({actions}) a
  ASOF JOIN days d ON a.instrument_id = d.instrument_id AND a.ex_date <= d.date
)
SELECT instrument_id, date,
  product(CASE
    WHEN kind IN ('split', 'consolidation') THEN face_after / face_before
    WHEN kind = 'bonus' THEN held / (held + new)
    WHEN kind = 'rights' AND issue_price < prev_close
      THEN (held * prev_close + new * issue_price) / ((held + new) * prev_close)
    ELSE 1 END) AS share_factor,
  bool_or(kind IN ('demerger', 'scheme') OR (kind = 'rights' AND issue_price IS NULL)) AS demerged,
  bool_or(kind = 'capital_reduction') AS reduced,
  coalesce(sum(cash) FILTER (WHERE kind = 'dividend'), 0) AS cash,
  string_agg(DISTINCT kind, ', ' ORDER BY kind) AS kinds
FROM placed WHERE prev_close IS NOT NULL
GROUP BY instrument_id, date
"""

PRICES_SQL = """
CREATE OR REPLACE VIEW in_prices AS
WITH walk AS (
  SELECT s.*, lag(s.close) OVER company AS prev_close, lag(s.date) OVER company AS prev_date,
    coalesce(e.share_factor, 1) AS share_factor, coalesce(e.demerged, false) AS demerged,
    coalesce(e.reduced, false) AS reduced, coalesce(e.cash, 0) AS cash, e.kinds
  FROM in_shares s LEFT JOIN in_events e USING (instrument_id, date)
  WINDOW company AS (PARTITION BY s.instrument_id ORDER BY s.date)
), demergers AS (
  SELECT *,
    coalesce(reduced OR date - prev_date > {days_away}, false) AS afresh,
    CASE WHEN demerged THEN least(1,
      (CASE WHEN abs(close / open - 1) > {band} THEN close ELSE open END) / (prev_close * share_factor))
    ELSE 1 END AS demerger_factor
  FROM walk
), factors AS (
  SELECT *,
    share_factor * demerger_factor AS price_factor,
    share_factor * demerger_factor
      * CASE WHEN cash < prev_close AND NOT demerged THEN 1 - cash / prev_close ELSE 1 END AS total_factor
  FROM demergers
), scaled AS (
  SELECT *,
    coalesce(product(share_factor) OVER later, 1) AS share_scale,
    coalesce(product(price_factor) OVER later, 1) AS price_scale,
    coalesce(product(total_factor) OVER later, 1) AS total_scale,
    sum(afresh::INTEGER) OVER (PARTITION BY instrument_id ORDER BY date) AS spell
  FROM factors
  WINDOW later AS (PARTITION BY instrument_id ORDER BY date ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING)
)
SELECT instrument_id, date, symbol, series, open, high, low, close, volume, prev_date, prev_close, kinds,
  price_factor, total_factor, cash, spell::INTEGER AS spell,
  CASE WHEN NOT afresh THEN close / (prev_close * price_factor) - 1 END AS ret,
  CASE WHEN NOT afresh THEN close / (prev_close * total_factor) - 1 END AS total_ret,
  open * price_scale AS adj_open, high * price_scale AS adj_high, low * price_scale AS adj_low,
  close * price_scale AS adj_close, volume / share_scale AS adj_volume,
  close * total_scale AS total_return_close
FROM scaled
"""

# A corporate action shows at the open and stays; a crash mostly comes during the day, and an odd
# opening trade does not last. So both the open and the close must be beyond NSE's daily band.
JUMPS_SQL = """
SELECT instrument_id, symbol, date, prev_date, prev_close, open, close, kinds
FROM (SELECT *, prev_close * total_factor AS base FROM in_prices WHERE total_ret IS NOT NULL)
WHERE abs(open - base) >= {rupees}
  AND (greatest(open, close) < base * {down} OR least(open, close) > base * {up})
ORDER BY date, instrument_id
"""


@dataclass(frozen=True)
class Jump:
    """A price jump no known action explains: a missing, wrong or misdated action, or a real shock."""

    instrument_id: str
    symbol: str
    day: date
    prev_date: date
    prev_close: float
    open: float
    close: float
    kinds: str | None  # the actions that day, which did not explain it


def _list(values: frozenset[str]) -> str:
    return ", ".join(quote(value) for value in sorted(values))


def create_views(con: duckdb.DuckDBPyConnection, locate: Callable[[str], str]) -> None:
    """Create `in_prices` (and the views under it); `locate` turns a lake key into a path or URL."""
    places = {
        "prices": quote(locate(CLEAN_PRICES_GLOB)),
        "history": quote(locate(HISTORY_KEY)),
        "actions": quote(locate(ACTIONS_KEY)),
        "start": quote(ADJUSTED_FROM.isoformat()),
        "share_series": _list(SHARE_SERIES),
        "series": _list(ACTION_SERIES),
        "entitlement": quote(ENTITLEMENT_SYMBOL),
        "days_away": SPELL_MAX_DAYS_AWAY,
        "band": DAILY_BAND,
    }
    for statement in (SHARES_SQL, EVENTS_SQL, PRICES_SQL):
        con.execute(statement.format(**places))


def unexplained_jumps(con: duckdb.DuckDBPyConnection) -> list[Jump]:
    """Every jump in `in_prices` that its known actions do not explain, oldest first."""
    found = con.execute(JUMPS_SQL.format(rupees=JUMP_MIN_RUPEES, down=JUMP_DOWN, up=JUMP_UP)).fetchall()
    return [Jump(*row) for row in found]
