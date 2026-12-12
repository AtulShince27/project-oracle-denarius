---
name: engineering-standards
description: Oracle Denarius engineering rules. Read before any coding, refactoring or code review in this repo, and before proposing a phase plan.
---

# Oracle Denarius engineering standards

These are the owner's non-negotiable rules. Read all of them before writing or changing code. If a request conflicts with a rule, stop and say so instead of working around it.

Plan of record: "Oracle Denarius — Phase-by-Phase Development Plan" (https://claude.ai/artifact/RFVgzYiUEYK65PR4VmfLVj). Roadmap board: https://claude.ai/artifact/DukZEXVx889zWNyP3VCk9U

## 1. Research and plan before code

- No code until the owner has given an explicit green light for that phase or task.
- Before asking for the green light: research the options (libraries, licences, data sources, costs), write the plan into the phase's section of the plan doc, and list the decisions that are still open.
- A green light covers only the scope it names. New scope needs a new plan and a new green light.

## 2. Test-driven development

- Write the failing test first, then the code that makes it pass, then refactor.
- Tools: Vitest (Jest-compatible API) and Supertest for the API; React Testing Library and MSW for web components; Playwright for end-to-end flows; pytest and Hypothesis for Python.
- New code needs at least 80% coverage. Every bug fix starts with a test that reproduces the bug.
- Tests must be deterministic: no live network, no wall-clock dependence, and seeded randomness. Spies are restored after each test (`restoreMocks`), and web tests fail on any unmocked request.
- Finance logic (indicators, signals, costs, tax, backtests) needs known-answer tests and a no-look-ahead test.

## 3. Logging at every breakpoint

- Use structured logs: pino in Node, structlog in Python, with the same field names in both.
- Event names follow `domain.action.outcome`, e.g. `market.quote.cache_hit`, `provider.yahoo.request_failed`, `db.watchlist.read_ok`.
- Every event carries: `reqId` (inside a request), `event`, `durationMs` (for timed steps), `source`, `outcome`, plus domain ids such as `symbol`.
- Log each step of a request: request received, validation passed or failed, cache hit or miss, external call start and end with latency, database or file read and write, response sent.
- Use `req.log` inside requests and the process logger elsewhere. Pass errors as `{ err }`.
- Never log secrets, tokens, passwords, full phone numbers or account numbers. Mask them.
- Logs are human-readable in development (pino-pretty) and JSON in production, with rotating files under `logs/`.

## 4. Errors

- HTTP errors use RFC 9457 Problem Details (`application/problem+json`): `type`, `title`, `status`, `detail`, `instance`, plus a stable `code`.
- Every error code lives in one catalogue (`constants/errors`), mapped to its HTTP status and default message. Never invent a code inline.
- Status codes: 400 bad input, 401/403 auth, 404 not found, 409 conflict, 422 valid but unusable, 429 rate-limited, 500 bug, 502 bad upstream response, 503 feature off or dependency down, 504 upstream timeout.
- Throw typed errors (`AppError` subclasses), never a plain `throw new Error` in feature code.
- Log every error once, at the boundary that handles it, with its code and cause. Messages say what went wrong and how to fix it.

## 5. Small, modular files with no duplication

- At most 250 lines per file and 50 lines per function. Cognitive complexity at most 15.
- Folder layout: feature-sliced (`features/<domain>/`), with helpers in `utils/`, constants in `constants/` and adapters in `infrastructure/`.
- Before writing a helper, search for an existing one. Never copy a function or a lookup table; move it to shared code instead.
- Cross-feature imports go through `shared/`, `packages/*`, or a feature's public service file.

## 6. No hard-coded constants

- Values shared across apps go in `packages/constants`. Values for one area go in that area's `constants/` folder, e.g. `apps/web/src/components/constants/` or `apps/api/constants/`.
- No literal copy text, thresholds, weights, colours, URLs, time spans or magic numbers inside components or services. Exceptions: 0, 1, -1, and array indexes.
- Financial parameters (costs, tax rates, signal weights) are constants with a source comment and an as-of date.

## 7. SonarQube

- Run SonarQube Community Build locally (Docker, `infra/`) with `pnpm sonar` before a phase or a large change closes.
- Quality gate: no new bugs or vulnerabilities, at least 80% coverage on new code, at most 3% duplication, and no new critical code smells.
- Record the gate result in the phase review.

## 8. Three failures, then stop and rethink

- Count consecutive failures on the same problem: an attempt the owner rejects, or a fix after which the same test, error or bug is still there.
- After the third failure in a row, make no fourth attempt. Do not keep looping on variations of the same approach.
- Instead, stop and tell the owner plainly that the approach has failed, with a short note: the goal, the three attempts, why each failed, and what is now known.
- Propose two or three genuinely different approaches with their trade-offs and a recommendation, then brainstorm with the owner.
- Restart only from the approach the two of you agree on. The count resets after an attempt succeeds.

## 9. Data freshness and retention

- History never goes stale; only the newest data point can. Freshness = missed trading sessions per market, from the exchange calendar.
- 1 missed session: the app warns with the as-of date. 3 missed sessions: timing signals and alerts are hidden for that market until the job catches up.
- Every R2 prefix has a fixed lifetime: `raw/` forever (bucket lock), `snapshots/` last 3 rebuilds and at most 30 days, `quarantine/` 30 days, `tmp/` 1 day, `runs/` forever. Lifetimes live in R2 lifecycle rules and in constants, never in ad hoc scripts.
- Stay inside R2's 10 GB free tier: warn at 7 GB, stop writing and fail the run at 9 GB.
- Least-privilege keys: the daily job gets Object Read & Write on the lake bucket only, and the app gets Object Read only. No Admin tokens in code, CI or `.env` files.
- Owner's exception (2026-12-12): the owner's Mac holds both keys, with no end date. NSE's old archive (2006 to 2024-07-05) answers only the Mac, so backfills and repairs run there. Only `lake nse-backfill` and `lake nse-update` use the write key; every other command reads with the read-only key. If the Mac is lost, rotate both keys in Cloudflare.
- Market data never enters git and is never served publicly.

## 10. Branches, pull requests and releases

- `main` is production. It changes only through a release PR from `dev`; no direct pushes, no force-pushes.
- `dev` is integration. All work reaches it through PRs; no direct pushes, no force-pushes.
- Work happens on short-lived branches cut from `dev`: `feat/<topic>`, `fix/<topic>`, `chore/<topic>`, `docs/<topic>`, `test/<topic>`. One milestone or one concern per branch.
- Commit messages and PR titles follow Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`; `!` or `BREAKING CHANGE:` for breaking changes).
- Every PR into `dev` passes CI (`pnpm check` and the Python checks) and is reviewed and merged by the owner. Feature PRs are squash-merged.
- A release is one PR from `dev` into `main`, opened when the owner asks for it. Merging it runs the release workflow: the next Semantic Version is derived from the commits, tagged `vMAJOR.MINOR.PATCH`, added to `CHANGELOG.md` and published as a GitHub Release.
- Versions stay `0.x` while the project is personal; `1.0.0` is reserved for a public product launch.
- Secrets never enter commits; CI reads them from the GitHub environment "Dev Environment".

## Before you finish any coding task

1. `pnpm check` passes (lint, format, types, unit tests, Python lint and tests), `pnpm test:e2e` passes, and coverage meets the bar.
2. ESLint, Ruff and type checks pass, and no file exceeds the size caps.
3. New endpoints emit their breakpoint log events and use catalogue errors.
4. No new hard-coded constants or duplicated helpers.
5. Push the work branch and open a PR into `dev` with a Conventional Commit title, a summary, the tests run and anything left open.
6. Tell the owner what changed, what was tested and anything left open.
