import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import type { WatchlistItem } from '@ft/types'
import { analysis, overview, quote, row, searchResults } from './fixtures'

/** Default happy-path API. Tests override single routes with `server.use(...)`. */
export const handlers = [
  http.get('/api/health', () => HttpResponse.json({ status: 'ok', marketData: 'live' })),
  http.get('/api/market/overview', () => HttpResponse.json(overview)),
  http.get('/api/market/search', () => HttpResponse.json(searchResults)),
  http.get('/api/market/quote/:symbol', ({ params }) => HttpResponse.json(quote({ symbol: String(params.symbol) }))),
  http.get('/api/market/history/:symbol', () => HttpResponse.json([])),
  http.get('/api/analysis/:symbol', () => HttpResponse.json(analysis())),
  http.get('/api/news/:symbol', () => HttpResponse.json([])),
  http.get('/api/insights/status', () => HttpResponse.json({ enabled: false })),
  http.get('/api/watchlist', () => HttpResponse.json([] as WatchlistItem[])),
  http.get('/api/watchlist/rows', () =>
    HttpResponse.json([row('AAPL', -20), row('RELIANCE.NS', 40), row('TCS.NS', 5)]),
  ),
]

export const server = setupServer(...handlers)

/** An RFC 9457 error response, as the API sends them. */
export const problem = (status: number, code: string, detail: string) =>
  HttpResponse.json(
    { type: `urn:oracle-denarius:problem:${code}`, title: code, status, code, detail },
    { status, headers: { 'content-type': 'application/problem+json' } },
  )
