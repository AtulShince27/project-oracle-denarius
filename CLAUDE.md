# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> **Read `docs/ENGINEERING_STANDARDS.md` (also offered as the `engineering-standards` skill) before any coding task.** No code is written without the owner's green light for that phase (plan: https://claude.ai/artifact/RFVgzYiUEYK65PR4VmfLVj). The rules there (TDD, breakpoint logging, RFC 9457 errors, 250-line file cap, no hard-coded constants, SonarQube gate) override anything below.

## Status: Phase 0 (foundations) built; SonarQube gate pending its first local run

Oracle Denarius is a private investing dashboard for one family, covering India (NSE/BSE, mutual funds) and US markets. **Web first**: `apps/web` + `apps/api` are the product; `services/quant` is the Python analytics service (skeleton until Phase 2). `apps/mobile` (Expo) is parked; don't touch it unless asked.

Project context and decisions live outside the repo in `~/Desktop/Oracle Denarius Docs/` and in the claude.ai project "Oracle Denarius". The repository root is **not** a git repo yet. `apps/mobile/.git` exists in isolation.

## Repo layout

pnpm workspace (`apps/*`, `packages/*`), all `@ft/*`. Source-only ESM packages (no build step).

- `apps/web` (`@ft/web`): Vite + React 19.1 + TS SPA. Dev :5173 proxies `/api` → :3000.
- `apps/api` (`@ft/api`): Express 5, TS, ESM, run by `tsx`. Entry `server.ts`, factory `app.ts`.
- `services/quant`: FastAPI + structlog + uv, port 8001. See its README.
- `packages/constants` (`@ft/constants`): **global constants** shared by api and web: time, market (ranges, benchmarks, labels), signal weights/thresholds/labels, indicator periods, math.
- `packages/types` (`@ft/types`): shared contracts, incl. `ProblemDetails`.
- `infra/docker-compose.yml`: SonarQube (+ its Postgres). Later: TimescaleDB, Redis.
- `apps/api/_legacy/`: original logging demo, not loaded.

## Commands (repo root)

| Command | What |
|---|---|
| `pnpm dev` / `dev:api` / `dev:web` / `dev:quant` | run the servers |
| `pnpm check` | lint + format check + typecheck + all unit tests + quant lint/tests. **Run before saying work is done.** `check:fix` formats with Prettier first. |
| `pnpm test` / `test:coverage` | vitest in constants, api, web (lcov in each `coverage/`) |
| `pnpm test:e2e` | Playwright against the real API in demo mode (ports 3100/5174, temp data dir) |
| `pnpm quant:sync` / `quant:test` / `quant:lint` | uv sync, pytest+coverage, ruff + mypy --strict |
| `pnpm lint` / `lint:fix` / `format` | ESLint 9 flat config / Prettier |
| `pnpm sonar:up` then `pnpm sonar` | start SonarQube, then coverage + scan (needs `SONAR_TOKEN`) |

Toolchain: pnpm 9 only (`engine-strict`), Node 22 (`.nvmrc`; `@sonar/scan` needs ≥22.12), React pinned to 19.1.0 via root overrides, Python ≥3.12 via uv.

## Lint rules that shape the code

ESLint (`eslint.config.js`): max 250 lines/file, 50 lines/function, sonarjs (cognitive complexity 15, no nested ternaries, no nested assignment, specific assertions), `@typescript-eslint/no-magic-numbers` (off in `constants/`, tests, `e2e/`), `throw new Error` banned (use `AppError`), react-hooks v7 (incl. the compiler's `refs` rule: destructure refs out of hook results before JSX). Python: ruff (C90 ≤10, PLR, PLR2004 magic numbers) + mypy strict.

## API architecture

Feature-sliced: `features/<domain>/{*.routes,*.service,*.test}.ts`.

- `market`: the **only** gateway to providers (`providers.ts` wraps every call in `timed()` and switches to demo data on `MARKET_DATA=demo`).
- `analysis`: `indicators.ts` (pure), `signal/` (prepare, snapshot, `components/{trend,momentum,entry,risk,relative}`, score, trackRecord), `analysis.service.ts` (throws `INSUFFICIENT_HISTORY`).
- `news`, `insights` (Claude explains the computed signal; 503 `FEATURE_DISABLED` without `ANTHROPIC_API_KEY`), `watchlist` (JSON store in `DATA_DIR`, timed reads/writes), `health` (also pings quant, forwarding `x-request-id`).
- `infrastructure/`: `http/fetchJson.ts` (timeout/network/404/non-2xx/bad JSON → catalogue codes; `extraHeaders` only for our own services), `cache/memoryCache.ts` (TTL + in-flight de-dupe, logs hit/miss/joined), `providers/{yahoo,yahooQuote,mfapi,mfapiMapping,demo,demoAssets}.ts`.
- `constants/`: `errors.ts` (**ERROR_CATALOGUE**: code → status, title, default detail), `logEvents.ts` (event names, field names, redaction paths), `http.ts`, `cache.ts`, `providers.ts`.

**Errors.** `throw new AppError('CODE', detail?, { cause, errors })`. `errorHandler` renders RFC 9457 `application/problem+json`: `{ type: 'urn:oracle-denarius:problem:<code>', title, status, detail, instance, code, requestId, errors? }`. 4xx → `http.request.rejected` (warn), 5xx → `http.request.failed` (error, with `err`). New failure kind = new catalogue entry + test.

**Logging.** pino + pino-http; daily rotating files in `logs/` (14 kept) unless `LOG_TO_FILE=false`. Every line: `event` (`domain.action.outcome`), human `msg`, `reqId`. Inside requests use `getLog()` (AsyncLocalStorage); `getRequestId()` for propagation. Wrap I/O in `timed(LOG_EVENTS.x, fields, fn)` → `started` (debug) / `succeeded` (+`durationMs`) / `failed` (warn, `code`, `reason`). Tests read logs via `readLogEvents()` from `shared/logging/memorySink.ts`.

**Symbols.** Yahoo tickers as-is (`RELIANCE.NS`, `.BO`, `AAPL`, `^NSEI`); mutual funds `MF:<AMFI code>` (`MF_PREFIX` in `@ft/constants`). URL-encode in routes.

**Timing signal.** Components in [−1,1]; weights trend .30, momentum .20, entry .20, risk .15, relative .15 (`SIGNAL_WEIGHTS`), renormalised over available components. Score = round(Σ·100). Labels via `labelForScore` (45/15/−15/−45). Track record: 63-session forward returns, in-sample, overlapping. Change weights/thresholds only in `@ft/constants` + tests + README.

## Web architecture

- `src/constants/`: `copy.ts` (**every user-facing string**), `app.ts` (routes, query keys/timing, locale), `format.ts`. Components never hold literal copy or numbers.
- `src/api/` (axios client; `errorMessage()` reads `ProblemDetails.detail`; react-query hooks), `src/store/prefs.ts` (zustand, persisted).
- `src/components/{common,signal,search,market,chart,asset,watchlist,layout}/`, each with a local `constants.ts` where needed. `src/pages/{Dashboard,Asset}.tsx`; Asset is lazy (recharts + react-markdown, ~560 kB chunk).
- `src/styles/`: per-area stylesheets (base, layout, controls, ledger, asset, coin, responsive) imported by `index.css`. Bronze is reserved for the timing signal. Young Serif headings, Schibsted Grotesk UI, sentence case.
- Tests: Vitest + jsdom + Testing Library + MSW (`src/test/{setup,server,fixtures,render}`; unhandled requests fail). E2E in `e2e/` imports `COPY` so specs never duplicate strings.

## Known gaps / next

1. No auth: keep the API on localhost/private network.
2. Unofficial data providers; license a feed before any public release.
3. Phase 1 (per plan): portfolio import (Kite Connect Personal), PostgreSQL/TimescaleDB, alerts.
