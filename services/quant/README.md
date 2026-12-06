# Quant service

Python service for the heavy analytics: backtests (NautilusTrader from Phase 2), factor research and anything that wants pandas/NumPy. The Node API calls it over HTTP on port 8001.

Phase 0 ships the skeleton only: `/health`, logging, errors and tests.

## Run

```bash
# once: install uv (https://docs.astral.sh/uv/), then from the repo root
pnpm quant:sync     # creates services/quant/.venv
pnpm dev:quant      # http://127.0.0.1:8001/health
pnpm quant:test     # pytest + coverage (coverage/coverage.xml for SonarQube)
pnpm quant:lint     # ruff check, ruff format --check, mypy --strict
```

Settings come from environment variables or `services/quant/.env`: `ENV`, `PORT` (8001), `LOG_LEVEL` (debug), `LOG_JSON` (false; set true in production).

## Conventions (same as the API)

- **Logs**: one structlog line per event. `event` is a dotted name (`http.request.completed`), `msg` is the human sentence. Shared field names: `reqId`, `durationMs`, `source`, `outcome`, `code`, `status`. Every line carries `service=quant`.
- **Request ids**: an incoming `x-request-id` is honoured when it is safe, so a call from the API logs under the API's `reqId`. Otherwise a UUID is minted. It's echoed in the response header.
- **Errors**: raise `AppError(ErrorCode.X)`, never a bare `Exception`. Responses are RFC 9457 `application/problem+json` with the same `type` URN scheme as the API. 4xx logs `http.request.rejected` at warning; 5xx logs `http.request.failed` at error with the traceback. Clients never see internals.
- **Constants** live in `src/quant/constants/`. No magic numbers in code (ruff `PLR2004`).
- **Size limits**: complexity ≤ 10 (ruff `C90`), ≤ 40 statements per function, 250 lines per file (enforced by SonarQube and review).
