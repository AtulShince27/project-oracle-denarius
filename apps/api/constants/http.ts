import { MS_PER_MINUTE, MS_PER_SECOND } from '@ft/constants'

export const HTTP_TIMEOUT_MS = 10 * MS_PER_SECOND
export const QUANT_HEALTH_TIMEOUT_MS = 2 * MS_PER_SECOND
export const USER_AGENT = 'oracle-denarius/0.1'
export const JSON_BODY_LIMIT = '100kb'

/** AI briefs cost money: at most this many per window per client. */
export const INSIGHT_RATE_LIMIT = { windowMs: 60 * MS_PER_MINUTE, limit: 60 }

/** Watchlist enrichment fans out to providers; keep it polite. */
export const WATCHLIST_CONCURRENCY = 4

export const DEFAULT_PORT = 3000

export const API_PREFIX = '/api'

export const ROUTES = {
  health: `${API_PREFIX}/health`,
  market: `${API_PREFIX}/market`,
  analysis: `${API_PREFIX}/analysis`,
  news: `${API_PREFIX}/news`,
  insights: `${API_PREFIX}/insights`,
  watchlist: `${API_PREFIX}/watchlist`,
} as const

export const HTTP_STATUS = { ok: 200, created: 201 } as const
