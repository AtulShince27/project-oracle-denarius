"""Adjusted Indian share prices, worked out when read: the `in_prices` view for research and backtests.

One row per company and trading day from 2010, across renames. Nothing extra is stored: the
view joins clean prices to the instruments history and the corporate actions, so it is always
in step with them.

- `ret`: the day's return with splits, bonuses, consolidations and rights taken out.
- `total_ret`: the same, with dividends added.
- `adj_*`: prices in today's shares, for charts. `total_return_close` also reinvests dividends.

Use the returns in models and backtests. A later split rescales every earlier `adj_*` price, so
those levels hold knowledge of the future; the returns do not change.

An action counts at the first trade on or after its ex-date, measured from the last close before
it. Returns use our own last close, so a day after a left-out Muhurat session shows no false move.
"""

from collections.abc import Callable

import duckdb

from quant.lake.duck import quote
from quant.lake.nse.constants import (
    ACTION_SERIES,
    ACTIONS_KEY,
    ADJUSTED_FROM,
    CLEAN_PRICES_GLOB,
    SHARE_SERIES,
)
from quant.lake.nse.instrument_table import HISTORY_KEY

PRICES_VIEW = "in_prices"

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
WHERE p.date >= DATE {start} AND p.series IN ({series})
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
  coalesce(sum(cash) FILTER (WHERE kind = 'dividend'), 0) AS cash,
  string_agg(DISTINCT kind, ', ' ORDER BY kind) AS kinds
FROM placed WHERE prev_close IS NOT NULL
GROUP BY instrument_id, date
"""

PRICES_SQL = """
CREATE OR REPLACE VIEW in_prices AS
WITH walk AS (
  SELECT s.*, lag(s.close) OVER company AS prev_close, lag(s.date) OVER company AS prev_date,
    coalesce(e.share_factor, 1) AS share_factor, coalesce(e.cash, 0) AS cash, e.kinds
  FROM in_shares s LEFT JOIN in_events e USING (instrument_id, date)
  WINDOW company AS (PARTITION BY s.instrument_id ORDER BY s.date)
), factors AS (
  SELECT *,
    share_factor * CASE WHEN cash < prev_close THEN 1 - cash / prev_close ELSE 1 END AS total_factor
  FROM walk
), scaled AS (
  SELECT *,
    coalesce(product(share_factor) OVER later, 1) AS share_scale,
    coalesce(product(total_factor) OVER later, 1) AS total_scale
  FROM factors
  WINDOW later AS (PARTITION BY instrument_id ORDER BY date ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING)
)
SELECT instrument_id, date, symbol, series, open, high, low, close, volume, prev_date, prev_close, kinds,
  share_factor, cash,
  close / (prev_close * share_factor) - 1 AS ret,
  close / (prev_close * total_factor) - 1 AS total_ret,
  open * share_scale AS adj_open, high * share_scale AS adj_high, low * share_scale AS adj_low,
  close * share_scale AS adj_close, volume / share_scale AS adj_volume,
  close * total_scale AS total_return_close
FROM scaled
"""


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
    }
    for statement in (SHARES_SQL, EVENTS_SQL, PRICES_SQL):
        con.execute(statement.format(**places))
