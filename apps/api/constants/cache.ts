import { MS_PER_HOUR, MS_PER_MINUTE } from '@ft/constants'

/** How long each kind of upstream answer is reused before asking again. */
export const CACHE_TTL_MS = {
  quote: MS_PER_MINUTE,
  history: 15 * MS_PER_MINUTE,
  search: MS_PER_HOUR,
  news: 10 * MS_PER_MINUTE,
  analysis: 15 * MS_PER_MINUTE,
  insight: MS_PER_HOUR,
  mfHistory: 6 * MS_PER_HOUR,
} as const

export const CACHE_MAX_ENTRIES = 2000

/** Cache key prefixes, one per kind of cached value. */
export const CACHE_KEY = {
  quote: 'quote',
  history: 'hist',
  search: 'search',
  news: 'news',
  analysis: 'analysis',
  insight: 'insight',
  mfScheme: 'mf',
} as const

export const cacheKey = (kind: keyof typeof CACHE_KEY, ...parts: string[]) => [CACHE_KEY[kind], ...parts].join(':')
