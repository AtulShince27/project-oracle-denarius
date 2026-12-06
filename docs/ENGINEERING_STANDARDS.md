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

## Before you finish any coding task

1. `pnpm check` passes (lint, format, types, unit tests, Python lint and tests), `pnpm test:e2e` passes, and coverage meets the bar.
2. ESLint, Ruff and type checks pass, and no file exceeds the size caps.
3. New endpoints emit their breakpoint log events and use catalogue errors.
4. No new hard-coded constants or duplicated helpers.
5. Tell the owner what changed, what was tested and anything left open.
