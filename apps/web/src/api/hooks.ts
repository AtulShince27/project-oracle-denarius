import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { HistoryRange } from '@ft/types'
import { QUERY_KEYS as K, QUERY_TIMING as T, SEARCH } from '../constants/app'
import { api } from './client'

export const useHealth = () => useQuery({ queryKey: [K.health], queryFn: api.health, ...T.status })

export const useOverview = () => useQuery({ queryKey: [K.overview], queryFn: api.overview, ...T.overview })

export const useSearch = (q: string) =>
  useQuery({
    queryKey: [K.search, q],
    queryFn: () => api.search(q),
    enabled: q.trim().length >= SEARCH.minLength,
    ...T.search,
  })

export const useQuote = (s: string) => useQuery({ queryKey: [K.quote, s], queryFn: () => api.quote(s), ...T.quote })

export const useHistory = (s: string, range: HistoryRange) =>
  useQuery({ queryKey: [K.history, s, range], queryFn: () => api.history(s, range), ...T.history })

export const useAnalysis = (s: string) =>
  useQuery({ queryKey: [K.analysis, s], queryFn: () => api.analysis(s), ...T.analysis })

export const useNews = (s: string) => useQuery({ queryKey: [K.news, s], queryFn: () => api.news(s), ...T.news })

export const useInsightStatus = () => useQuery({ queryKey: [K.insightStatus], queryFn: api.insightStatus, ...T.status })

export const useWatchlistRows = () =>
  useQuery({ queryKey: [K.watchlistRows], queryFn: api.watchlistRows, ...T.watchlistRows })

export const useWatchlist = () => useQuery({ queryKey: [K.watchlist], queryFn: api.watchlist, ...T.watchlist })

export function useWatchlistMutations() {
  const qc = useQueryClient()
  // Returned so the mutation stays pending until both lists have refetched:
  // buttons re-enable only once the screen shows the change.
  const refresh = () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: [K.watchlist] }),
      qc.invalidateQueries({ queryKey: [K.watchlistRows] }),
    ])
  return {
    add: useMutation({ mutationFn: api.addToWatchlist, onSuccess: refresh }),
    remove: useMutation({ mutationFn: api.removeFromWatchlist, onSuccess: refresh }),
  }
}

export const useInsight = () => useMutation({ mutationFn: api.insight })
