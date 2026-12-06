import { tmpdir } from 'node:os'
import { join } from 'node:path'

/** Ports kept clear of the dev servers (3000 / 5173) so e2e can run alongside them. */
export const E2E_PORTS = { api: 3100, web: 5174 } as const

export const E2E_URLS = {
  api: `http://localhost:${E2E_PORTS.api}`,
  web: `http://localhost:${E2E_PORTS.web}`,
} as const

/** Fresh per run so the seeded watchlist is always the starting point. */
export const E2E_DATA_DIR = join(tmpdir(), 'oracle-denarius-e2e')

export const E2E_TIMEOUTS = { serverStartMs: 60_000, testMs: 30_000, expectMs: 10_000 } as const

/** Seeded and demo assets the specs rely on (see apps/api watchlist seed and demo assets). */
export const E2E_ASSETS = {
  seeded: { symbol: 'AAPL', name: 'Apple Inc.' },
  searchable: { query: 'Parag', name: 'Parag Parikh Flexi Cap Fund - Direct Plan - Growth' },
  unknown: 'ZZZNOTREAL',
} as const

export const SEEDED_COUNT = 7
