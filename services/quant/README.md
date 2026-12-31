# Quant service

Python service for the heavy analytics: backtests (NautilusTrader from Phase 2), factor research and anything that wants pandas/NumPy. The Node API calls it over HTTP on port 8001.

Endpoints: `/health` and `/prices/{symbol}` (adjusted NSE share prices from the local copy of the lake).

## Run

```bash
# once: install uv (https://docs.astral.sh/uv/), then from the repo root
pnpm quant:sync     # creates services/quant/.venv
pnpm dev:quant      # http://127.0.0.1:8001/health
pnpm quant:test     # pytest + coverage (coverage/coverage.xml for SonarQube)
pnpm quant:lint     # ruff check, ruff format --check, mypy --strict
```

Settings come from environment variables or `services/quant/.env`: `ENV`, `PORT` (8001), `LOG_LEVEL` (debug), `LOG_JSON` (false; set true in production), `LAKE_COPY_DIR` (`services/quant/data/lake`). The R2 keys come from the root `.env`.

## Conventions (same as the API)

- **Logs**: one structlog line per event. `event` is a dotted name (`http.request.completed`), `msg` is the human sentence. Shared field names: `reqId`, `durationMs`, `source`, `outcome`, `code`, `status`. Every line carries `service=quant`.
- **Request ids**: an incoming `x-request-id` is honoured when it is safe, so a call from the API logs under the API's `reqId`. Otherwise a UUID is minted. It's echoed in the response header.
- **Errors**: raise `AppError(ErrorCode.X)`, never a bare `Exception`. Responses are RFC 9457 `application/problem+json` with the same `type` URN scheme as the API. 4xx logs `http.request.rejected` at warning; 5xx logs `http.request.failed` at error with the traceback. Clients never see internals.
- **Constants** live in `src/quant/constants/`. No magic numbers in code (ruff `PLR2004`).
- **Size limits**: complexity ≤ 10 (ruff `C90`), ≤ 40 statements per function, 250 lines per file (enforced by SonarQube and review).

## The data lake (`quant.lake`, Phase 1)

Parquet files in Cloudflare R2, read with DuckDB. Layout, lifetimes and limits follow rule 9 of the engineering standards and live in `src/quant/lake/constants.py`.

| Module | Job |
| --- | --- |
| `settings.py` | R2 settings from the root `.env` (or CI's "Dev Environment"); read-only and read-write keys never mix |
| `storage.py` | R2 over the S3 API; every call logged (`lake.r2.*`), errors mapped to `LAKE_*` catalogue codes |
| `duck.py` | DuckDB session with an R2 secret; `r2://bucket/key` URLs |
| `local_copy.py`, `copy_folder.py`, `copy_timer.py` | The service's own copy of the clean files it reads, in `services/quant/data/lake/` (git-ignored, about 170 MB; two copies share unchanged files). Refreshed at start-up and every 15 minutes with the read-only key: only files whose R2 version changed are downloaded. A set is used only when the job wrote it in order (prices, instruments, corporate actions) and both tables reach its newest price, so a half-finished run never shows (`lake.copy.waiting`: info while the job runs, a warning once the copy is a session behind). A damaged copy is fetched again. No keys, or R2 down: the service still starts and keeps the last copy |
| `price_history.py` (and `routes/prices.py`) | `GET /prices/{symbol}?from=YYYY-MM-DD`: one NSE share's adjusted open, high, low, close and volume plus `totalReturnClose` (dividends reinvested), from the local copy. An old ticker finds the company under its new name. Bars start after the last long absence or capital reduction. `asOf`, `missedSessions` and `freshness` (`fresh`, `behind`, `stale`) describe the lake; a session counts as missed from midnight in India, once the nightly runs have had their time. `LAKE_COPY_NOT_READY` (503) and `SYMBOL_NOT_IN_LAKE` (404) tell the API to use another source |
| `calendars.py` | NSE (XBOM) and NYSE sessions, with `SESSIONS_ADDED` / `SESSIONS_REMOVED` correcting holidays the exchange moved (Muharram 2013); past the library's Indian holiday data it counts weekdays minus `EXTRA_HOLIDAYS`, and logs `calendar.holidays.unconfirmed` for a year with none recorded |
| `guards.py` | Freshness (1 missed session warns, 3 block signals) and size (7 GB warns, 9 GB stops) |
| `runs.py` | One Parquet row per job and dataset under `runs/` |
| `quality.py` | Checks return failing rows; those rows go to `quarantine/` |
| `connection.py`, `cli.py` | `lake check-connection`, `lake size` and `lake nse-probe` |
| `nse/urls.py` | Which NSE file holds a day: the old CM bhavcopy up to 2024-07-05, UDiFF from 2024-07-08; its URL and `raw/` key |
| `nse/download.py` | One request a second, 30 s timeout. 429, 5xx and network errors get 3 retries with doubling waits, then `NSE_UNAVAILABLE` listing every reason. 404 → `NSE_FILE_MISSING`, 403 → `NSE_ACCESS_DENIED`. Any other status, or a body that is not a zip file (a block page), → `NSE_BAD_RESPONSE` at once |
| `nse/raw.py` | Stores each file once under `raw/nse/bhavcopy/<yyyy>/<mm>/` with its SHA-256; the same bytes again is a no-op, different bytes are refused, and nothing that is not a zip file is ever written |
| `nse/formats.py`, `nse/parse.py` | Read either format into one table (`date, symbol, series, isin, open, high, low, close, last, prev_close, volume, turnover, trades, source`). The header must match a known layout exactly (CM without ISIN, as in 2006; CM with ISIN; UDiFF); a new NSE layout fails, naming the missing and unexpected columns. Every row must have the header's cell count and a date, symbol and series; numbers must be plain digits. Every series is kept and prices stay unadjusted. Anything unexpected fails with `NSE_FORMAT_UNKNOWN`, naming the line and column |
| `nse/listings.py` | Daily rows → listings (one security's run on a ticker). Shares (`EQ`, `BE`, `BZ`) key on symbol and ISIN, so a move between those series is one listing; every other series (bonds, warrants, preference shares…) is its own security. Without an ISIN (before 2011-06-22), a ticker absent for more than `NO_ISIN_MAX_GAP_SESSIONS` (20) sessions starts a new listing |
| `nse/instruments.py`, `nse/identity.py` | One stable id per company. Listings join only on a shared ISIN, the same share ticker continuing on the very next session (within `HANDOVER_TOLERANCE_SESSIONS` instead: the first ISIN after the no-ISIN years, or a split's new ISIN with the same issuer code and security type, the first 9 characters; never if the symbol-change list says the ticker changed hands that day), or a symbol-change entry with exactly one old and one new listing inside the same tolerance. Ids: `IN-<earliest ISIN>`, or `IN-<SYMBOL>-<first day>` if it never had one. Gaps, same-day takeovers, shared symbols, changes that do not line up and overlaps go to review, never guessed; changes outside the range are counted |
| `nse/renames.py` | Reads NSE's `symbolchange.csv` (old symbol, new symbol, effective date), exact layout only |
| `nse/checks.py` | Row checks before clean/: no duplicate day+symbol+series, a close above zero, other prices above zero when present, low and high bracketing open and close. Failing rows go to `quarantine/`; a year fails only when more than 0.5% of its rows do (`QUARANTINE_FAIL_FRACTION`), and the year's log line counts failures per check either way (one row can fail several checks). Moves over 25% are counted for review only (splits, until milestone 3) |
| `nse/clean.py` | Rebuilds one year: reuses raw files already in the lake, downloads the rest, parses, checks, snapshots the previous clean file (last 3 runs kept), writes `clean/prices/market=IN/year=<yyyy>/part.parquet` with `ingested_at`, and logs the run. Checks the 9 GB stop first; a lake that refuses stops the run instead of marking days missing |
| `nse/backfill.py` | `lake nse-backfill --from-year --to-year` (2006 to this year) and `lake nse-update` (the year of the latest completed session; in January the previous year too). One command is one run id. Both need the write key, and both rebuild the instruments table at the end with the same run id; a lake refusal or unexpected error stops the run and lists the years not attempted |
| `nse/update.py` | The gate in front of `lake nse-update`: when the clean year, the instruments table, the corporate actions and the benchmark already reach the latest session, it logs "nothing new" and stops. With `--if-published` (the 20:00 IST run) a file NSE has not posted yet is a warning; without it a missing file fails the rebuild. To force a rebuild of a year, use `nse-backfill` for that year |
| `nse/index_series.py` | Asks NSE Indices for the Nifty 50 price and total-return series (`/BackPage/` on niftyindices.com) and reads the answers; anything unexpected is refused |
| `nse/benchmark.py` | Run by `nse-backfill` and `nse-update` last: keeps `clean/benchmarks/nifty50.parquet` (open, high, low, close and total return, from 2006), the benchmark Indian picks are measured against. The first run takes the whole history, later runs the last two weeks. Written only if its days are exactly our sessions, high and low hold open and close, and total return moves with price. The newest day may be late or corrected by NSE (a warning); a change to an older day fails for review |
| `nse/pr_files.py` | Run by `nse-backfill` and `nse-update` after the prices: keeps NSE's daily PR zip (the day's corporate actions and other reports) for every session from 2010-01-04, whole, under `raw/nse/pr/<yyyy>/<mm>/`. A file already stored is never asked for again. The latest session's file not posted yet is a warning; any older session without a file fails the run |
| `nse/notices.py` | Reads the corporate-actions file (`Bc`) inside a PR zip. The files repeat every coming action daily and NSE corrects or withdraws them until the ex-date, so a notice counts from its own ex-date's file (or the last session's before it). One that only that file leaves out, while the session before listed it, still counts: NSE did this to most actions from late 2022 to October 2023 |
| `nse/purposes.py`, `nse/purpose_words.py` | Reads NSE's free-text purposes: dividend (every amount paid that day added up), bonus, split, consolidation, rights (premium over face value), demerger, scheme, capital reduction, buyback. The spellings are patterns in `purpose_words.py`; add a new one there with a test. A purpose with a word or number the reader does not know has no effect and goes to review |
| `nse/notice_table.py`, `nse/actions.py`, `nse/action_table.py` | Run by `nse-backfill` and `nse-update` after the PR files: `clean/corporate_actions/market=IN/` with `notices/year=<yyyy>.parquet` (what NSE listed), `actions.parquet` (one row per instrument, ex-date and kind) and `reviews.parquet` (unclear, conflicting, undated, late or unlinked notices, each with its reason). A year is read again when it is asked for when raw/ has more of its PR files than last time, or when the reading rules change (`NOTICE_RULES_VERSION`), so the first run fills in every year from 2010 and takes longer. A session without a PR file is a gap: its actions are left out, never taken from an older file, and later runs keep trying. `possibly_cut` marks purposes that fill NSE's 25 characters and end in a number: a digit may be missing |
| `nse/action_fixes.py`, `nse/action_fixes.toml` | The owner's fixes where NSE's files are wrong or silent, each with its reason. `[[action]]` events replace NSE's notice for that kind of action on that day; `[[no_action]]` events say nothing happened. Either settles that day's reviews of the ticker, except one that names another kind of action |
| `nse/repeats.py` | One event listed on two dates counts once, on the later one: NSE moves actions, and sometimes gives two ex-dates for one record date. The same dividend twice within 7 days is kept and reviewed as `repeated` |
| `nse/face_values.py` | The price of each rights share: NSE gives only the premium, so the face value is added from the company's splits, or from the market-cap file in the PR zip (there from about 2024). An unknown one goes to review as `no_face_value`, and its worth is measured at the open instead |
| `research.py` | `create_views(con, locate)` makes the DuckDB view `in_prices`: adjusted Indian prices and returns from 2010, one row per company and day, worked out when read. **Use `total_ret` in models and backtests**: it never changes when a later action is added, while `adj_*` levels do. Do not look across a change of `spell` |
| `nse/jumps.py` | Run after the actions, over every year: each opening price jump of more than about a fifth that lasted the day and that no known action explains goes to `clean/corporate_actions/market=IN/jumps.parquet`, and one from the last 7 days is also logged as `lake.nse.jumps.unexplained`. Smaller actions, and anything missing on a demerger's day, do not show here; comparing with BSE's list finds those |
| `nse/index_changes.toml`, `nse/index_changes.py`, `nse/index_members.py` | Who was in the Nifty 50, from 2010-01-04. The TOML file holds the starting list and every change with its source; each ticker is linked to its instrument on that day, so a membership survives renames. Written to `clean/index_members/market=IN/nifty50.parquet` (`valid_to` empty = a member on the newest session; an announced change waits for its day). Today's members are first compared with NSE's published list: a member it no longer lists fails the step, an extra name is a warning for up to 60 days, and NSE may be unreachable for at most 30 |
| `nse/instrument_table.py` | Links the identity columns of every clean year into `clean/instruments/market=IN/{history,instruments,reviews}.parquet` with the symbol-change list and the owner's overrides. Run at the end of `nse-backfill` and `nse-update` (no command of its own: only those two hold the write key); skipped when the price run stopped. All three tables are snapshotted before any is replaced |
| `nse/holidays.py` | `lake nse-holidays --from-year --to-year`: asks NSE for the daily file of every day the calendar has no session for, weekends included (NSE trades on some Saturdays and Sundays: budget days, disaster-recovery tests). A file means a missed trading day (add it to `SESSIONS_ADDED` in `lake/constants.py`). Diwali Muhurat sessions are left out of the lake on purpose (`MUHURAT_SESSIONS`, dropped from the calendar even where the library counts one) and not asked about; writes nothing, needs no lake key |
| `nse/symbol_changes.py` | NSE's symbol-change list, kept in `raw/nse/reference/symbolchange/` per day (and per run if it changed that day). Only an unreachable NSE falls back to the latest stored copy, at most 30 days old; a moved file, a block page or a new layout fails the build, and unreadable bytes go to `quarantine/nse_reference/` |
| `nse/overrides.py`, `nse/overrides.toml` | The owner's list of listings to link by hand (`[[link]]` with a reason and two or more listings). A bad entry stops the build with `LAKE_OVERRIDE_INVALID` |
| `snapshots.py` | Copies a file to `snapshots/<run>/` before it is replaced and keeps only the newest 3 runs |
| `nse/linkcheck.py` | `lake nse-link`: runs the linker on real files for a range of days and reports instruments and review items, writing nothing |
| `nse/probe.py` | Downloads a few days and logs size and checksum, writing nothing; `--parse` also reads each file and reports its row count |

From the repo root:

```bash
pnpm lake:check   # your read-only key can list and read, and is refused writes
pnpm lake:size    # bucket size against the 7 GB warn and 9 GB stop limits
pnpm lake:nse-probe                      # can this machine download NSE's files? (writes nothing)
pnpm lake:nse-probe --date 2024-07-08    # specific trading days
pnpm lake:nse-probe --parse              # also read each file and report its row count
pnpm lake:nse-link --from 2010-01-01 --to 2010-03-31  # link real days into instruments and report
pnpm lake:nse-backfill --from-year 2025 --to-year 2026 # rebuild clean years (write key only)
pnpm lake:nse-update                                   # rebuild this year if NSE has a newer session (write key only)
pnpm lake:nse-holidays --from-year 2006 --to-year 2026 # check calendar holidays against NSE (no key)
```

**If NSE changes an old benchmark value**, the update fails with `BENCHMARK_CHECK_FAILED` and names the days; the stored values stay. Compare them with niftyindices.com (Reports, Historical data). If NSE's new values are right, delete `clean/benchmarks/nifty50.parquet` in the R2 dashboard: the next run rebuilds the whole series from 2006. Every answer NSE Indices gave stays in `raw/nse/index/nifty50/`.

**When NSE announces a Nifty 50 change** (about four weeks ahead, usually for the end of March and September), add a `[[change]]` with its date, tickers and press-release link to `nse/index_changes.toml`. If one is forgotten, the update fails with `INDEX_MEMBERS_INVALID` and names the companies; the stored table stays as it was.

**If the log warns of an unexplained price jump** (`lake.nse.jumps.unexplained`), look the company up on NSE or BSE. If there was a split, bonus, rights issue or demerger, add it to `nse/action_fixes.toml` with its source; if it was news, there is nothing to do.

**If the corporate-actions step fails** with `NSE_FORMAT_UNKNOWN`, NSE's file for the named day has a new layout; prices and instruments are already written, and the next run tries the actions again. An empty file from NSE (it happened on 2022-01-10) is a warning, and the session before it is used. To read an old year again, run `nse-backfill` for that year.

Company ids live in `clean/instruments/` (next PR), not in the yearly price files: an id depends on a company's whole history, so keeping them apart lets a single year rebuild on its own.

The "NSE clean update" workflow runs `lake nse-update` on GitHub with the job's write key every weekday at 20:00 IST (`--if-published`) and 23:00 IST, and `lake nse-holidays` on the 1st of each month; it can also be started by hand. Schedules run from `main`. The "NSE download probe" workflow runs the same check from GitHub's runners on pull requests that touch `nse/`. Test files are made up; real NSE files never go into git (rule 9).

The write key is checked in CI: run the "Lake connection check" workflow from the Actions tab.
