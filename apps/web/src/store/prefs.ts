import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { HistoryRange } from '@ft/types'
import { DEFAULT_CHART_RANGE } from '@ft/constants'
import { PREFS_STORAGE_KEY } from '../constants/app'

export type RegionFilter = 'ALL' | 'IN' | 'US'

interface Prefs {
  chartRange: HistoryRange
  showAverages: boolean
  region: RegionFilter
  setChartRange: (r: HistoryRange) => void
  toggleAverages: () => void
  setRegion: (r: RegionFilter) => void
}

/** UI preferences only; server data lives in React Query. */
export const usePrefs = create<Prefs>()(
  persist(
    (set) => ({
      chartRange: DEFAULT_CHART_RANGE,
      showAverages: true,
      region: 'ALL',
      setChartRange: (chartRange) => set({ chartRange }),
      toggleAverages: () => set((s) => ({ showAverages: !s.showAverages })),
      setRegion: (region) => set({ region }),
    }),
    { name: PREFS_STORAGE_KEY },
  ),
)
