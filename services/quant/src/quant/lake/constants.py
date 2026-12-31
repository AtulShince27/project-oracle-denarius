"""Lake layout, lifetimes, freshness and size limits (engineering standards, rule 9)."""

from datetime import date, time, timedelta
from enum import StrEnum
from typing import Final


class Prefix(StrEnum):
    RAW = "raw/"
    CLEAN = "clean/"
    RESEARCH = "research/"
    SNAPSHOTS = "snapshots/"
    QUARANTINE = "quarantine/"
    TMP = "tmp/"
    RUNS = "runs/"


# Days each prefix is kept; None means forever. R2 lifecycle rules (set in the
# Cloudflare dashboard) and a bucket lock on raw/ enforce these; tests pin them.
LIFETIME_DAYS: Final[dict[Prefix, int | None]] = {
    Prefix.RAW: None,
    Prefix.CLEAN: None,
    Prefix.RESEARCH: None,
    Prefix.SNAPSHOTS: 30,
    Prefix.QUARANTINE: 30,
    Prefix.TMP: 1,
    Prefix.RUNS: None,
}
SNAPSHOTS_KEPT: Final = 3
SNAPSHOT_KEY_TEMPLATE: Final = Prefix.SNAPSHOTS + "{run_id}/{key}"

BYTES_PER_GB: Final = 1024**3
FREE_TIER_BYTES: Final = 10 * BYTES_PER_GB
SIZE_WARN_BYTES: Final = 7 * BYTES_PER_GB
SIZE_STOP_BYTES: Final = 9 * BYTES_PER_GB

# The quant service's local copy of the clean files (`local_copy.py`), under Settings.lake_copy_dir.
COPY_PREFIX: Final = "copy-"
COPY_FOLDER_TEMPLATE: Final = COPY_PREFIX + "{number:06d}"
COPY_INCOMING: Final = "incoming-"
COPY_MANIFEST: Final = "copy.json"
# One look lists 3 prefixes; at this pace that is under 1% of R2's free 1 million listings a month.
COPY_REFRESH_SECONDS: Final = 15 * 60
# Short, so that a dead network holds up a refresh (or a shutdown) for seconds; the timer tries again.
COPY_CONNECT_TIMEOUT_SECONDS: Final = 5
COPY_READ_TIMEOUT_SECONDS: Final = 15
COPY_MAX_ATTEMPTS: Final = 2

FRESHNESS_WARN_SESSIONS: Final = 1
FRESHNESS_BLOCK_SESSIONS: Final = 3
# A session counts as missed only once the nightly job has had its time: from the 15:30 close to
# midnight in India, after the 20:00 run and the 23:00 one.
INDIA_UPDATE_GRACE: Final = timedelta(hours=8, minutes=30)


class Market(StrEnum):
    INDIA = "IN"
    US = "US"


# exchange_calendars codes. NSE and BSE close on the same trading holidays,
# so the BSE calendar (XBOM) serves NSE too.
CALENDAR_CODE: Final[dict[Market, str]] = {Market.INDIA: "XBOM", Market.US: "XNYS"}
CALENDAR_START: Final = "2006-01-01"
FIRST_LAKE_YEAR: Final = date.fromisoformat(CALENDAR_START).year
# Sessions to look back when no data exists yet; any value above the block
# threshold marks the market stale.
NO_DATA_MISSED_SESSIONS: Final = 10_000

# Indian trading holidays beyond the calendar library's coverage (it ends with 2026), from NSE
# circulars; weekend holidays need no entry. Add each year's dates before 1 January, or every
# holiday reports a missing file in the scheduled update.
# 2027: NSE circular NSE/CMTR/78111 (Capital Market, 2026-12-22), the 10 weekday holidays.
INDIA_EXTRA_HOLIDAYS: Final[frozenset[date]] = frozenset(
    {
        date(2027, 1, 26),  # Republic Day
        date(2027, 3, 10),  # Id-Ul-Fitr (Ramadan Eid)
        date(2027, 3, 22),  # Holi
        date(2027, 3, 26),  # Good Friday
        date(2027, 4, 14),  # Dr. Baba Saheb Ambedkar Jayanti
        date(2027, 4, 15),  # Shri Ram Navami
        date(2027, 4, 19),  # Shri Mahavir Jayanti
        date(2027, 5, 17),  # Bakri Id
        date(2027, 6, 16),  # Muharram
        date(2027, 10, 29),  # Diwali Laxmi Pujan (Muhurat trading that evening)
    }
)
EXTRA_HOLIDAYS: Final[dict[Market, frozenset[date]]] = {Market.INDIA: INDIA_EXTRA_HOLIDAYS, Market.US: frozenset()}

# Muhurat trading: a one-hour Diwali evening session, usually on an exchange holiday or a
# weekend. NSE publishes a daily file for it, but the lake leaves these out (owner's decision,
# 2026-12-12) so every stored day is a full session. The calendar drops them even where the
# library counts one as a normal day (2007, 2008, 2010-2012). Weekday dates 2014-2025 found by
# `lake nse-holidays` (2026-12-12); weekend dates by the m3 probe (2026-12-13), each proved by
# its NSE file; the library's pre-2014 weekday dates are that year's Diwali (Lakshmi Puja).
INDIA_MUHURAT_SESSIONS: Final[frozenset[date]] = frozenset(
    {
        date(2006, 10, 21),
        date(2007, 11, 9),
        date(2008, 10, 28),
        date(2009, 10, 17),
        date(2010, 11, 5),
        date(2011, 10, 26),
        date(2012, 11, 13),
        date(2013, 11, 3),
        date(2014, 10, 23),
        date(2015, 11, 11),
        date(2016, 10, 30),
        date(2017, 10, 19),
        date(2018, 11, 7),
        date(2019, 10, 27),
        date(2020, 11, 14),
        date(2021, 11, 4),
        date(2022, 10, 24),
        date(2023, 11, 12),
        date(2024, 11, 1),
        date(2025, 10, 21),
        date(2026, 11, 8),
        date(2027, 10, 29),  # NSE/CMTR/78111: Muhurat on Diwali Laxmi Pujan, timings to follow
    }
)
MUHURAT_SESSIONS: Final[dict[Market, frozenset[date]]] = {Market.INDIA: INDIA_MUHURAT_SESSIONS, Market.US: frozenset()}

# Corrections to the calendar library inside its coverage, where the exchange changed a
# holiday after the library's data was written. Found by the backfill (a 404 on a "session").
# 2013: NSE/BSE moved Muharram from 14 to 15 November on 13 November 2013
# (Business Standard, 2013-11-13: "Trading holiday now on Friday for Moharram").
# Special sessions on days the library marks closed: Saturday and Sunday sessions (budget days
# 2015-02-28, 2020-02-01, 2026-02-01; disaster-recovery tests 2014-03-22, 2024-03-02,
# 2024-05-18; others NSE scheduled). Each proved by NSE's daily file and by the next day's
# previous closes matching that file's closes for every share (m3 probe, 2026-12-13).
INDIA_CALENDAR_SESSIONS_ADDED: Final[frozenset[date]] = frozenset(
    {
        date(2006, 4, 29),
        date(2006, 6, 25),
        date(2010, 2, 6),
        date(2012, 1, 7),
        date(2012, 3, 3),
        date(2012, 4, 28),
        date(2012, 9, 8),
        date(2013, 5, 11),
        date(2013, 11, 14),
        date(2014, 3, 22),
        date(2015, 2, 28),
        date(2020, 2, 1),
        date(2024, 3, 2),
        date(2024, 5, 18),
        date(2026, 2, 1),
    }
)
INDIA_CALENDAR_SESSIONS_REMOVED: Final[frozenset[date]] = frozenset({date(2013, 11, 15)})
SESSIONS_ADDED: Final[dict[Market, frozenset[date]]] = {
    Market.INDIA: INDIA_CALENDAR_SESSIONS_ADDED,
    Market.US: frozenset(),
}
SESSIONS_REMOVED: Final[dict[Market, frozenset[date]]] = {
    Market.INDIA: INDIA_CALENDAR_SESSIONS_REMOVED,
    Market.US: frozenset(),
}

# Regular session close in each exchange's own timezone; used only past the
# calendar library's coverage. Source: NSE and NYSE trading hours.
SESSION_CLOSE: Final[dict[Market, tuple[str, time]]] = {
    Market.INDIA: ("Asia/Kolkata", time(15, 30)),
    Market.US: ("America/New_York", time(16, 0)),
}

R2_ENDPOINT_TEMPLATE: Final = "https://{account_id}.r2.cloudflarestorage.com"
R2_REGION: Final = "auto"
PROBE_KEY_TEMPLATE: Final = Prefix.TMP + "connection-check/{run_id}.txt"
PROBE_BODY: Final = b"oracle-denarius connection check"

# Process exit codes for the `lake` command.
EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
