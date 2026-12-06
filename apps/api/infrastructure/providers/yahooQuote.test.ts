import { describe, expect, it } from 'vitest'
import { AppError } from '../../shared/errors'
import { toProviderError } from './yahoo'
import { toQuote } from './yahooQuote'

describe('toQuote', () => {
  it('maps an Indian equity quote', () => {
    const q = toQuote('RELIANCE.NS', {
      regularMarketPrice: 2900.5,
      regularMarketPreviousClose: 2880,
      currency: 'INR',
      longName: 'Reliance Industries Limited',
      quoteType: 'EQUITY',
      exchange: 'NSI',
      fullExchangeName: 'NSE',
      regularMarketTime: new Date('2026-12-04T10:00:00Z'),
    })
    expect(q).toMatchObject({ price: 2900.5, currency: 'INR', kind: 'EQUITY', region: 'IN', exchange: 'NSE' })
    expect(q.asOf).toBe('2026-12-04T10:00:00.000Z')
    expect(q.marketCap).toBeNull()
  })

  it('rejects a quote without a price as SYMBOL_NOT_FOUND', () => {
    expect(() => toQuote('XYZ', { currency: 'USD' })).toThrow(AppError)
    expect(() => toQuote('XYZ', undefined)).toThrow(/no quote for XYZ/)
  })
})

describe('toProviderError', () => {
  it.each([
    ['Quote not found for ticker symbol: XYZ', 'SYMBOL_NOT_FOUND'],
    ['No data found, symbol may be delisted', 'SYMBOL_NOT_FOUND'],
    ['Unexpected token < in JSON', 'UPSTREAM_BAD_RESPONSE'],
  ])('%s → %s', (message, code) => {
    expect(toProviderError(new Error(message), 'XYZ').code).toBe(code)
  })

  it('passes AppErrors through unchanged', () => {
    const e = new AppError('UPSTREAM_TIMEOUT')
    expect(toProviderError(e, 'X')).toBe(e)
  })
})
