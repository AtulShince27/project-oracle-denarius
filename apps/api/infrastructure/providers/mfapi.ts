// Adapter over MFAPI.in: free daily NAV history for Indian mutual funds,
// sourced from AMFI. Synthetic symbol format: `MF:<scheme code>`.
import type { SearchResult } from '@ft/types'
import { MF_PREFIX } from '@ft/constants'
import { MF_PLAN_PREFERENCE, MFAPI, PROVIDER_NAME } from '../../constants/providers'
import { AppError } from '../../shared/errors'
import { fetchJson } from '../http/fetchJson'
import { toScheme, type MfScheme, type MfSchemeResponse } from './mfapiMapping'

export { mfQuote, type MfScheme } from './mfapiMapping'

export async function mfScheme(code: string): Promise<MfScheme> {
  if (!MFAPI.schemeCodePattern.test(code)) {
    throw new AppError('SYMBOL_NOT_FOUND', `"${code}" is not a mutual fund scheme code`)
  }
  const res = await fetchJson<MfSchemeResponse>(PROVIDER_NAME.mfapi, `${MFAPI.baseUrl}/${code}`)
  return toScheme(code, res)
}

const planScore = (name: string) =>
  (/direct/i.test(name) ? MF_PLAN_PREFERENCE.direct : 0) + (/growth/i.test(name) ? MF_PLAN_PREFERENCE.growth : 0)

export async function mfSearch(query: string): Promise<SearchResult[]> {
  const res = await fetchJson<{ schemeCode: number; schemeName: string }[]>(
    PROVIDER_NAME.mfapi,
    `${MFAPI.baseUrl}/search?q=${encodeURIComponent(query)}`,
  )
  return [...res]
    .sort((a, b) => planScore(b.schemeName) - planScore(a.schemeName))
    .slice(0, MFAPI.searchResults)
    .map((r) => ({
      symbol: MF_PREFIX + r.schemeCode,
      name: r.schemeName,
      exchange: MFAPI.fundHouse,
      kind: 'MUTUALFUND' as const,
      region: 'IN' as const,
    }))
}
