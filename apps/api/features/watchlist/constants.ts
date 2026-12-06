import type { WatchlistItem } from '@ft/types'

export const WATCHLIST_FILE = 'watchlist.json'

export const WATCHLIST_LIMITS = { symbolLength: 40, nameLength: 200, noteLength: 500 } as const

const EPOCH = new Date(0).toISOString()

/** Starting list when no watchlist file exists yet. */
export const WATCHLIST_SEED: WatchlistItem[] = [
  { symbol: 'RELIANCE.NS', name: 'Reliance Industries' },
  { symbol: 'HDFCBANK.NS', name: 'HDFC Bank' },
  { symbol: 'TCS.NS', name: 'Tata Consultancy Services' },
  { symbol: 'NIFTYBEES.NS', name: 'Nippon India ETF Nifty 50 BeES' },
  { symbol: 'AAPL', name: 'Apple' },
  { symbol: 'MSFT', name: 'Microsoft' },
  { symbol: 'VOO', name: 'Vanguard S&P 500 ETF' },
].map((i) => ({ ...i, addedAt: EPOCH }))

export const JSON_INDENT = 2
