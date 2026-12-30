"""NSE archive locations, file names and download manners.

Sources (checked 2026-12-11):
- Old CM bhavcopy, last published 2024-07-05; replaced by UDiFF from 2024-07-08
  (NSE circular 62424, 2024-06-12; https://www.nseindia.com/all-reports).
- Both live on the plain file host nsearchives.nseindia.com.
"""

from datetime import date
from typing import Final

from quant.lake.constants import Prefix

ARCHIVE_HOST: Final = "https://nsearchives.nseindia.com"
UDIFF_START: Final = date(2024, 7, 8)

CM_URL_TEMPLATE: Final = ARCHIVE_HOST + "/content/historical/EQUITIES/{yyyy}/{mon}/{name}"
CM_NAME_TEMPLATE: Final = "cm{dd}{mon}{yyyy}bhav.csv.zip"
UDIFF_URL_TEMPLATE: Final = ARCHIVE_HOST + "/content/cm/{name}"
UDIFF_NAME_TEMPLATE: Final = "BhavCopy_NSE_CM_0_0_0_{yyyymmdd}_F_0000.csv.zip"

# The daily PR zip: about 24 files, among them the day's corporate actions (the Bc file).
# NSE serves none before 2010-01-04 at either address (m3 probe from the Mac, 2026-12-13).
# Kept whole in raw/ (owner's decision, 2026-12-14); which members are worth keeping is
# reviewed in a later phase.
PR_START: Final = date(2010, 1, 4)
PR_URL_TEMPLATE: Final = ARCHIVE_HOST + "/archives/equities/bhavcopy/pr/{name}"
PR_NAME_TEMPLATE: Final = "PR{ddmmyy}.zip"
PR_RAW_KEY_TEMPLATE: Final = Prefix.RAW + "nse/pr/{yyyy}/{mm}/{name}"
PR_RAW_PREFIX: Final = Prefix.RAW + "nse/pr/"
PR_RAW_YEAR_PREFIX: Final = PR_RAW_PREFIX + "{yyyy}/"
PR_NAME_DATE_FORMAT: Final = "PR%d%m%y.zip"  # reads the day back from a stored name

# Spelled out, not taken from %b, so the machine's locale can never change a URL.
MONTH_ABBREVIATIONS: Final = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")

RAW_KEY_TEMPLATE: Final = Prefix.RAW + "nse/bhavcopy/{yyyy}/{mm}/{name}"

# Download manners: one request a second, bounded waits, a few retries with
# doubling back-off. Identify the client honestly.
USER_AGENT: Final = "oracle-denarius/0.1 (private family research; daily EOD files only)"
REQUEST_INTERVAL_S: Final = 1.0
TIMEOUT_S: Final = 30.0
MAX_RETRIES: Final = 3
BACKOFF_BASE_S: Final = 2.0

# Only these statuses are worth another try; any other non-200 fails at once.
RETRYABLE_STATUSES: Final = frozenset({429, 500, 502, 503, 504})

ZIP_SUFFIX: Final = ".zip"
HTML_CONTENT_TYPE: Final = "text/html"  # what a block or error page arrives as
# NSE's list of every ticker change, with the day it took effect (plain CSV, not zipped).
SYMBOL_CHANGES_NAME: Final = "symbolchange.csv"
SYMBOL_CHANGES_URL: Final = ARCHIVE_HOST + "/content/equities/" + SYMBOL_CHANGES_NAME

# Both formats are .csv.zip files. Anything else (a block page, an empty body)
# is refused before it can count as a download or reach raw/.
ZIP_MAGIC: Final = b"PK\x03\x04"

# Days the probe fetches when none are given: the first trading day of the
# lake, a day in the old format's middle years, and a recent UDiFF day.
PROBE_DEFAULT_DAYS: Final = (date(2006, 1, 2), date(2015, 3, 9), date(2026, 12, 10))

# Instrument ids (rule: our own stable id; ISINs and tickers are dated attributes).
# Built from the company's earliest ISIN, or, if it never had one, its first symbol
# and first trading day, so every rebuild gives the same id without a registry.
INSTRUMENT_ID_FROM_ISIN: Final = "IN-{isin}"
INSTRUMENT_ID_FROM_SYMBOL: Final = "IN-{symbol}-{first:%Y%m%d}"
INSTRUMENT_ID_FROM_SYMBOL_SERIES: Final = "IN-{symbol}-{series}-{first:%Y%m%d}"  # a non-share security, no ISIN

# Series NSE uses for a company's shares (rolling, trade-for-trade, non-compliant).
# Only these link by symbol; every other series (bonds N1.., warrants W1.., preference
# P1.., depository receipts DR...) is a separate security. Census of cm30DEC2011,
# 2026-12-11: EQ 1469, BE 29, then N1-N6, NC, NL, NO, W1, W2, P1, P2, Q2, MF, DR.
SHARE_SERIES: Final = frozenset({"EQ", "BE", "BZ"})

# `lake nse-link` logs at most this many review items of each kind one by one; the rest are
# counted. Per kind, so a common kind can never hide examples of a rarer one.
REVIEW_LOG_PER_KIND: Final = 10

# Without an ISIN nothing proves a ticker back after an absence is the same company.
# The files list only securities that traded, so short absences are normal; past this
# many missed sessions (about a month) the ticker starts a new listing and the linker
# decides, sending anything doubtful to review.
NO_ISIN_MAX_GAP_SESSIONS: Final = 20

# Thin trading means a stock can miss the exact day of a handover. Three handovers allow
# this many missed sessions: the first ISIN after the no-ISIN years (ISIN column added
# 2011-06-22), a listed symbol change, and a split's new ISIN from the same issuer.
# Other ISIN-to-ISIN changes stay strict.
HANDOVER_TOLERANCE_SESSIONS: Final = NO_ISIN_MAX_GAP_SESSIONS
# An ISIN's first 9 characters: country, issuer code and security type (INE483S01020 -> INE483S01).
# A split or consolidation keeps them and changes only the serial; the owner decided (2026-12-13)
# that such a change after a pause of at most HANDOVER_TOLERANCE_SESSIONS is the same security.
# For fund units (INF...) the 9 characters name the fund house, not the fund: a ticker reused by
# another fund of the same house within the tolerance would join too. Accepted as very unlikely;
# an ETF unit split under the same ticker is the case it is for (AXISGOLD, ICICINXT50).
ISIN_ISSUER_AND_TYPE_LENGTH: Final = 9

# A day's close more than this fraction away from the previous close is listed for
# review (plan: 25%). Not a failure: splits and bonuses do it until corporate actions
# arrive in milestone 3.
BIG_MOVE_FRACTION: Final = 0.25
# A year fails when more than this fraction of its rows is quarantined. Real NSE files carry
# a few bad rows most years (2010: 206 of 352,707, 0.06%); below the limit they are still
# quarantined for 30 days and logged as a warning. Owner's decision, 2026-12-12.
QUARANTINE_FAIL_FRACTION: Final = 0.005

# Clean prices: one Parquet file per year, rebuilt whole from raw/ (plan: Lake layout).
CLEAN_PRICES_PREFIX: Final = Prefix.CLEAN + "prices/market=IN/"
CLEAN_PRICES_KEY_TEMPLATE: Final = CLEAN_PRICES_PREFIX + "year={year}/part.parquet"
CLEAN_PRICES_GLOB: Final = CLEAN_PRICES_KEY_TEMPLATE.replace("{year}", "*")
CLEAN_QUARANTINE_KEY_TEMPLATE: Final = Prefix.QUARANTINE + "nse_prices/{run_id}/year={year}.parquet"
CLEAN_JOB: Final = "nse_clean"
DATASET_TEMPLATE: Final = "nse_prices_{year}"
INGESTED_AT: Final = "ingested_at"  # every clean row carries source (from the parser) and this

# Instrument tables (task 4b): rebuilt whole from every clean year.
INSTRUMENTS_KEY_TEMPLATE: Final = Prefix.CLEAN + "instruments/market=IN/{table}.parquet"
INSTRUMENTS_JOB: Final = "nse_instruments"
INSTRUMENTS_DATASET: Final = "nse_instruments"
# NSE's symbol-change list changes over time, so each day's copy is kept, dated, in raw/.
SYMBOL_CHANGES_RAW_TEMPLATE: Final = Prefix.RAW + "nse/reference/symbolchange/{name}.csv"
SYMBOL_CHANGES_QUARANTINE_TEMPLATE: Final = Prefix.QUARANTINE + "nse_reference/{run_id}/" + SYMBOL_CHANGES_NAME
# How old a stored copy may be when NSE is unreachable. NSE adds a few renames a month, so a
# copy older than a month would leave recent renames unlinked; past this the build fails instead.
# Set 2026-12-12 with the instruments table (PR for task 4b); change it here only.
SYMBOL_CHANGES_MAX_AGE_DAYS: Final = 30
ISO_DATE_LENGTH: Final = 10

# The Nifty 50 benchmark, from NSE Indices' historical-data service (address checked from the
# Mac, 2026-12-30). Non-browser agents are left hanging there, so the agent names a browser
# engine first and then says who we are.
INDEX_SITE: Final = "https://www.niftyindices.com"
INDEX_URL_TEMPLATE: Final = INDEX_SITE + "/BackPage/{endpoint}"
INDEX_NAME: Final = "NIFTY 50"
INDEX_HEADERS: Final[dict[str, str]] = {
    "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) oracle-denarius-research/0.1",
    "accept": "application/json, text/javascript, */*",
    "referer": INDEX_SITE + "/reports/historical-data",
    "x-requested-with": "XMLHttpRequest",
}
BENCHMARK_START: Final = date(2006, 1, 1)
BENCHMARK_KEY: Final = Prefix.CLEAN + "benchmarks/nifty50.parquet"
BENCHMARK_RAW_TEMPLATE: Final = Prefix.RAW + "nse/index/nifty50/{series}/{yyyy}/{first}_{last}_{run_id}.json"
BENCHMARK_JOB: Final = "nse_benchmark"
BENCHMARK_DATASET: Final = "nse_benchmark_nifty50"
BENCHMARK_SOURCE: Final = "nse_indices"
# Each update asks again for the last two weeks: at least five sessions even around holidays,
# enough to notice NSE revising a recent value.
BENCHMARK_OVERLAP_DAYS: Final = 14
BENCHMARK_VALUE_TOLERANCE: Final = 0.005  # index points; NSE publishes two decimals
# How far one day's total return may trail or lead the price's. Rounding explains a tiny lag;
# the lead is the day's dividends. From 2006 to 2026-12-29 no day trails by more than 0.002% or
# leads by more than 0.21% (checked 2026-12-30), so these limits only catch bad values.
TOTAL_RETURN_MAX_LAG: Final = 0.0005
TOTAL_RETURN_MAX_LEAD: Final = 0.01
# The probe asks the index site for these days, to show a machine can reach it.
PROBE_INDEX_SPAN: Final = (date(2026, 12, 7), date(2026, 12, 10))

# Corporate actions (milestone 3, task 2a), from the Bc file in each day's PR zip.
# Shares, and shares on NSE's small-company platform (SM, and ST for trade-for-trade).
ACTION_SERIES: Final = SHARE_SERIES | {"SM", "ST"}
ACTIONS_PREFIX: Final = Prefix.CLEAN + "corporate_actions/market=IN/"
NOTICES_PREFIX: Final = ACTIONS_PREFIX + "notices/"
NOTICES_KEY_TEMPLATE: Final = NOTICES_PREFIX + "year={year}.parquet"
ACTIONS_KEY: Final = ACTIONS_PREFIX + "actions.parquet"
ACTION_REVIEWS_KEY: Final = ACTIONS_PREFIX + "reviews.parquet"
JUMPS_KEY: Final = ACTIONS_PREFIX + "jumps.parquet"  # price jumps no known action explains
ACTIONS_JOB: Final = "nse_actions"
ACTIONS_DATASET: Final = "nse_actions"
ACTIONS_SOURCE: Final = "nse_pr"
# A day on which the stock did not trade (an ex-date, an index change) links to the listing around it, if its last
# trade before or first trade after is at most this many calendar days away.
ACTION_LINK_MAX_DAYS: Final = 30
# How far ahead to look for the session after the newest file; no NSE break lasts this long.
NEXT_SESSION_SEARCH_DAYS: Final = 14

# Nifty 50 members by date (milestone 3, task 4), from nse/index_changes.toml.
INDEX_LIST_URL: Final = ARCHIVE_HOST + "/content/indices/ind_nifty50list.csv"
MEMBERS_KEY: Final = Prefix.CLEAN + "index_members/market=IN/nifty50.parquet"
MEMBERS_JOB: Final = "nse_members"
MEMBERS_DATASET: Final = "nse_members_nifty50"
# NSE may post its new list a few days before or after the change counts.
INDEX_LIST_GRACE_DAYS: Final = 7
# How long the members may go unchecked while NSE's list cannot be reached.
INDEX_UNCHECKED_MAX_DAYS: Final = 30
# How long NSE may list a company we do not: split-offs stay from a few days (TMCV, KWIL) to some weeks.
INDEX_EXTRA_MAX_DAYS: Final = 60

# Adjusted prices start with NSE's corporate-action files (owner's decision, 2026-12-30).
ADJUSTED_FROM: Final = PR_START

# Raise it when the rules for reading PR files change: every finished year is then read again.
NOTICE_RULES_VERSION: Final = 2
# The same terms again within this many days of a notice NSE dropped early: the action was moved, not repeated.
ACTION_MOVED_MAX_DAYS: Final = 30
ACTION_REPEATED_MAX_DAYS: Final = 7  # the same dividend twice this close together is looked at

# Adjusted prices (lake/research.py), checked on every price from 2010 to 2026 (2026-12-30).
ENTITLEMENT_SYMBOL: Final = r"-RE\d*$"  # ALPHA-RE, ALPHA-RE1: the right to buy new shares, traded for some days
DAILY_BAND: Final = 0.20  # NSE's widest daily price band
SPELL_MAX_DAYS_AWAY: Final = 90  # calendar days without a trade; after more, a company starts afresh
JUMP_DOWN: Final = 0.79  # just beyond the daily band
JUMP_UP: Final = 1.26
JUMP_WARN_DAYS: Final = 7  # a jump this close to the newest session is also logged as a warning
JUMP_MIN_RUPEES: Final = 0.5  # below this, a few ticks of a penny share would count
