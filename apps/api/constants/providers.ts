/** Names used in the `source` log field and in error details. */
export const SOURCE = {
  yahoo: 'yahoo',
  mfapi: 'mfapi',
  anthropic: 'anthropic',
  quant: 'quant',
  demo: 'demo',
  watchlistFile: 'watchlist-file',
} as const

export const PROVIDER_NAME = {
  yahoo: 'Yahoo Finance',
  mfapi: 'MFAPI',
  anthropic: 'Anthropic',
} as const

export const YAHOO = {
  searchResults: 12,
  newsResults: 12,
  suppressNotices: ['yahooSurvey'] as const,
  /** Messages from yahoo-finance2 that mean "this symbol does not exist". */
  notFoundPattern: /not found|no data|invalid|delisted/i,
}

export const MFAPI = {
  baseUrl: 'https://api.mfapi.in/mf',
  searchResults: 10,
  /** Fund results shown alongside stock results in search. */
  searchResultsInMixedSearch: 5,
  /** NAVs are published after market close; this is the time used for `asOf`. */
  navPublishTimeIst: 'T18:30:00+05:30',
  schemeCodePattern: /^\d+$/,
  fundHouse: 'AMFI',
  marketState: 'NAV',
}

/** How much search prefers Direct-Growth fund plans (cheapest, cleanest NAV series). */
export const MF_PLAN_PREFERENCE = { direct: 2, growth: 1 } as const

export const MIN_SEARCH_LENGTH = 2
export const MAX_SEARCH_LENGTH = 80
export const NEWS_SHOWN_TO_AI = 8
