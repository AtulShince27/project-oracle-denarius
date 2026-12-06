import { describe, expect, it } from 'vitest'
import { demoHistory, demoNews, demoQuote, demoSearch } from './demo'

describe('demo provider', () => {
  it('is deterministic per symbol and skips weekends', () => {
    const a = demoHistory('AAPL', '1y')
    const b = demoHistory('AAPL', '1y')
    expect(a.map((p) => p.close)).toEqual(b.map((p) => p.close))
    expect(a.every((p) => ![0, 6].includes(new Date(p.date).getUTCDay()))).toBe(true)
  })

  it('quotes funds without intraday range', () => {
    const q = demoQuote('MF:122639')
    expect(q.kind).toBe('MUTUALFUND')
    expect(q.dayHigh).toBeNull()
  })

  it('finds assets by name or symbol', () => {
    expect(demoSearch('reliance')[0].symbol).toBe('RELIANCE.NS')
    expect(demoSearch('zzz')).toEqual([])
  })

  it('throws SYMBOL_NOT_FOUND for unknown symbols', () => {
    expect(() => demoQuote('UNKNOWN')).toThrow(/No demo data/)
  })

  it('labels its headlines as demo', () => {
    expect(demoNews('AAPL').every((n) => n.title.startsWith('Demo headline'))).toBe(true)
  })
})
