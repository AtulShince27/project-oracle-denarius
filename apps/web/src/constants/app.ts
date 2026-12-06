import { MS_PER_MINUTE, MS_PER_SECOND } from '@ft/constants'

export const API_BASE = '/api'

/** HTTP timeouts: normal calls, and calls that fan out or wait on an LLM. */
export const HTTP_TIMEOUT_MS = 30 * MS_PER_SECOND
export const SLOW_HTTP_TIMEOUT_MS = 90 * MS_PER_SECOND

/** How long React Query treats each answer as fresh, and how often it refetches. */
export const QUERY_TIMING = {
  overview: { staleTime: MS_PER_MINUTE, refetchInterval: 2 * MS_PER_MINUTE },
  quote: { staleTime: MS_PER_MINUTE, refetchInterval: 2 * MS_PER_MINUTE },
  search: { staleTime: 10 * MS_PER_MINUTE },
  history: { staleTime: 10 * MS_PER_MINUTE },
  analysis: { staleTime: 10 * MS_PER_MINUTE },
  news: { staleTime: 10 * MS_PER_MINUTE },
  status: { staleTime: 10 * MS_PER_MINUTE },
  watchlistRows: { staleTime: 2 * MS_PER_MINUTE, refetchInterval: 5 * MS_PER_MINUTE },
  watchlist: { staleTime: 5 * MS_PER_MINUTE },
} as const

export const QUERY_KEYS = {
  health: 'health',
  overview: 'overview',
  search: 'search',
  quote: 'quote',
  history: 'history',
  analysis: 'analysis',
  news: 'news',
  insightStatus: 'insight-status',
  watchlistRows: 'watchlist-rows',
  watchlist: 'watchlist',
} as const

export const PATHS = {
  home: '/',
  asset: '/asset/:symbol',
  assetOf: (symbol: string) => `/asset/${encodeURIComponent(symbol)}`,
} as const

export const PREFS_STORAGE_KEY = 'od-prefs'

export const SEARCH = { minLength: 2, debounceMs: 250, blurCloseMs: 150, hotkey: '/' } as const

export const NEWS_SHOWN = 8

/** Placeholder cells shown while the market strip loads. */
export const STRIP_PLACEHOLDERS = 8

export const MARKET_STATE_NAV = 'NAV'

export const LOCALE = { IN: 'en-IN', US: 'en-US' } as const

export const PROBLEM_CONTENT_TYPE = 'application/problem+json'
