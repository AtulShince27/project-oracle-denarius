# Oracle Denarius

A private investing-intelligence dashboard for the family, covering Indian (NSE/BSE, mutual funds) and US markets. It compiles prices, technical indicators, a rule-based timing signal with its own track record, headlines, and an optional AI brief from Claude.

> Decision support for our own research, not investment advice.

## Quick start

Needs Node 22 LTS (pinned in `.nvmrc`) and pnpm 9. npm and yarn are blocked on purpose.

One-time setup with nvm:

```bash
nvm install          # reads .nvmrc → Node 22
nvm use
npm install -g pnpm@9   # nvm keeps global tools per Node version
```

Then:

```bash
pnpm install
cp apps/api/.env.example apps/api/.env   # then edit; ANTHROPIC_API_KEY is optional
pnpm dev                                  # API on :3000 + web on :5173
```

Open http://localhost:5173.

Optional: the Python quant service (needed from Phase 2; the API reports it "down" until then, which is fine). Install [uv](https://docs.astral.sh/uv/), then `pnpm quant:sync && pnpm dev:quant`.

| Command | What it does |
|---|---|
| `pnpm dev` | API and web app together |
| `pnpm dev:api` / `dev:web` / `dev:quant` | One at a time |
| `pnpm check` | Everything a change must pass: lint, formatting, types, unit tests, Python lint and tests |
| `pnpm check:fix` | Formats the code with Prettier first, then runs `pnpm check` |
| `pnpm test` | Unit tests (constants, API, web) |
| `pnpm test:e2e` | Browser tests (first time: `pnpm --filter @ft/web exec playwright install chromium`) |
| `pnpm test:coverage` | Unit tests with coverage reports |
| `pnpm build` | Production build of the web app |

No internet? Set `MARKET_DATA=demo` in `apps/api/.env` to get synthetic data; the UI shows a banner while it is on.

## Code quality with SonarQube

Needs Docker Desktop.

1. `pnpm sonar:up` starts SonarQube on http://localhost:9000 (it takes a minute or two the first time). Log in as `admin` / `admin` and set a new password.
2. Create a project manually with key `oracle-denarius`, choose "Locally", and generate a token.
3. `export SONAR_TOKEN=<token>` (or put it in your shell profile), then `pnpm sonar`. It runs all tests with coverage and uploads the analysis.
4. `pnpm infra:down` stops it; the results are kept.

## Logs

The API writes human-readable lines to the terminal and JSON lines to `apps/api/logs/` (one file a day, 14 kept). Every line has an `event` like `provider.quote.succeeded`, a sentence in `msg`, and a `reqId`. Search one request across the API and the quant service with `grep <reqId>`. Error responses use the standard `application/problem+json` format with a stable `code`.

## What's inside

- `apps/web` is the browser app (Vite + React + TypeScript): watchlist ranked by timing score, asset pages with chart, indicators, signal, track record, headlines and AI brief.
- `apps/api` is the Express API: market data adapters (Yahoo Finance, MFAPI.in), indicator engine, timing signal, watchlist store, Claude explainer.
- `packages/constants` holds global constants (signal weights, ranges, labels); `packages/types` the shared contracts.
- `services/quant` is the Python service for backtests and heavy analytics (skeleton for now).
- `infra/` holds docker-compose for SonarQube (and later the database).
- `apps/mobile` is the Expo app, parked until the web MVP has proven itself.

## Searching

- Indian stocks and ETFs: `RELIANCE.NS`, `HDFCBANK.NS`, `NIFTYBEES.NS` (NSE) or `.BO` (BSE). Searching by name works too.
- US: `AAPL`, `VOO`.
- Mutual funds: search by name ("Parag Parikh flexi"); they appear as `MF:<AMFI scheme code>`.
- Indices: `^NSEI` (Nifty 50), `^BSESN` (Sensex), `^GSPC` (S&P 500).

## The timing signal, in one paragraph

A score from −100 to +100 built from five parts: trend (30%, price vs 50/200-day averages), momentum (20%, MACD and 3-month return), entry timing (20%, RSI, Bollinger position, pullback depth), risk regime (15%, current volatility vs its norm), and relative strength (15%, vs Nifty 50 or S&P 500). Each asset page shows how the labels played out on that asset's own five-year history, so you can see when the rules don't fit an asset. It is a transparent baseline that the learned models in `Oracle Denarius Docs/deep_learning_pipeline_architecture.html` will later need to beat.

## Data sources and their limits

Yahoo Finance (through `yahoo-finance2`) and MFAPI.in are free and unofficial. They are fine for personal use, can be delayed or break without notice, and are **not** licensed for a commercial product. Replace them before any public launch.
