import axios, { AxiosError } from 'axios'
import type {
  Analysis,
  HistoryRange,
  InsightResponse,
  MarketOverviewItem,
  NewsItem,
  PricePoint,
  ProblemDetails,
  Quote,
  SearchResult,
  WatchlistItem,
  WatchlistRow,
} from '@ft/types'
import { API_BASE, HTTP_TIMEOUT_MS, SLOW_HTTP_TIMEOUT_MS } from '../constants/app'
import { COPY } from '../constants/copy'

const http = axios.create({ baseURL: import.meta.env.VITE_API_BASE ?? API_BASE, timeout: HTTP_TIMEOUT_MS })

const isProblem = (body: unknown): body is ProblemDetails =>
  typeof body === 'object' && body !== null && 'code' in body && 'status' in body

/** Turns API and network failures into one sentence for the screen. */
export function errorMessage(err: unknown): string {
  if (err instanceof AxiosError) {
    const body: unknown = err.response?.data
    if (isProblem(body)) return body.detail ?? body.title
    if (!err.response) return COPY.errors.apiUnreachable
    return COPY.errors.requestFailed(err.response.status)
  }
  return err instanceof Error ? err.message : COPY.errors.generic
}

const enc = encodeURIComponent
const data = <T>(p: Promise<{ data: T }>) => p.then((r) => r.data)

export interface Health {
  status: string
  marketData: 'live' | 'demo'
}

export const api = {
  health: () => data(http.get<Health>('/health')),
  overview: () => data(http.get<MarketOverviewItem[]>('/market/overview')),
  search: (q: string) => data(http.get<SearchResult[]>('/market/search', { params: { q } })),
  quote: (s: string) => data(http.get<Quote>(`/market/quote/${enc(s)}`)),
  history: (s: string, range: HistoryRange) =>
    data(http.get<PricePoint[]>(`/market/history/${enc(s)}`, { params: { range } })),
  analysis: (s: string) => data(http.get<Analysis>(`/analysis/${enc(s)}`)),
  news: (s: string) => data(http.get<NewsItem[]>(`/news/${enc(s)}`)),
  insightStatus: () => data(http.get<{ enabled: boolean }>('/insights/status')),
  insight: (s: string) =>
    data(http.post<InsightResponse>(`/insights/${enc(s)}`, undefined, { timeout: SLOW_HTTP_TIMEOUT_MS })),
  watchlistRows: () => data(http.get<WatchlistRow[]>('/watchlist/rows', { timeout: SLOW_HTTP_TIMEOUT_MS })),
  watchlist: () => data(http.get<WatchlistItem[]>('/watchlist')),
  addToWatchlist: (item: { symbol: string; name: string }) => data(http.post<WatchlistItem[]>('/watchlist', item)),
  removeFromWatchlist: (s: string) => data(http.delete<WatchlistItem[]>(`/watchlist/${enc(s)}`)),
}
