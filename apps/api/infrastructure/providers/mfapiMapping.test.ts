import { describe, expect, it } from 'vitest'
import { isoFromDmy, mfQuote, toScheme } from './mfapiMapping'

const RESPONSE = {
  meta: {
    fund_house: 'PPFAS Mutual Fund',
    scheme_category: 'Flexi Cap',
    scheme_name: 'Parag Parikh Flexi Cap - Direct Growth',
  },
  // MFAPI lists newest first.
  data: [
    { date: '05-12-2026', nav: '91.20' },
    { date: '04-12-2026', nav: '90.00' },
    { date: '03-12-2026', nav: 'bad' },
    { date: '05-12-2025', nav: '80.00' },
  ],
}

describe('MFAPI mapping', () => {
  it('converts dd-mm-yyyy dates', () => {
    expect(isoFromDmy('05-12-2026')).toBe('2026-12-05')
  })

  it('sorts history ascending and drops invalid NAVs', () => {
    const s = toScheme('122639', RESPONSE)
    expect(s.history.map((p) => p.date)).toEqual(['2025-12-05', '2026-12-04', '2026-12-05'])
  })

  it('builds a quote from the last two NAVs', () => {
    const q = mfQuote(toScheme('122639', RESPONSE))
    expect(q).toMatchObject({
      symbol: 'MF:122639',
      price: 91.2,
      previousClose: 90,
      currency: 'INR',
      kind: 'MUTUALFUND',
    })
    expect(q.changePercent).toBeCloseTo(1.3333, 3)
    expect(q.fiftyTwoWeekLow).toBe(80)
  })

  it('rejects an unknown scheme as SYMBOL_NOT_FOUND', () => {
    expect(() => toScheme('1', { meta: {}, data: [] })).toThrow(/no scheme 1/)
  })
})
