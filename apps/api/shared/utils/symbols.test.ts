import { describe, expect, it } from 'vitest'
import { benchmarkFor, isMutualFund, kindFromYahoo, mfCode, normaliseSymbol, regionOf } from './symbols'

describe('symbols', () => {
  it.each([
    ['RELIANCE.NS', undefined, 'IN'],
    ['500325.BO', undefined, 'IN'],
    ['^NSEI', undefined, 'IN'],
    ['MF:122639', undefined, 'IN'],
    ['AAPL', undefined, 'US'],
    ['BRK.B', 'NYQ', 'US'],
    ['VOD.L', 'LSE', 'OTHER'],
  ])('%s (%s) is in region %s', (symbol, exchange, region) => {
    expect(regionOf(symbol, exchange)).toBe(region)
  })

  it('picks the benchmark by region and skips indices and currencies', () => {
    expect(benchmarkFor('TCS.NS', 'IN')).toBe('^NSEI')
    expect(benchmarkFor('AAPL', 'US')).toBe('^GSPC')
    expect(benchmarkFor('^NSEI', 'IN')).toBeNull()
    expect(benchmarkFor('INR=X', 'IN')).toBeNull()
    expect(benchmarkFor('VOD.L', 'OTHER')).toBeNull()
  })

  it('normalises user input', () => {
    expect(normaliseSymbol(' reliance.ns ')).toBe('RELIANCE.NS')
    expect(normaliseSymbol('mf:122639')).toBe('MF:122639')
    expect(normaliseSymbol(['msft', 'x'])).toBe('MSFT')
    expect(normaliseSymbol('%5ENSEI')).toBe('^NSEI')
  })

  it('maps Yahoo quote types', () => {
    expect(kindFromYahoo('etf')).toBe('ETF')
    expect(kindFromYahoo('FUTURE')).toBe('OTHER')
    expect(kindFromYahoo()).toBe('OTHER')
  })

  it('splits mutual-fund symbols', () => {
    expect(isMutualFund('MF:1')).toBe(true)
    expect(mfCode('MF:122639')).toBe('122639')
  })
})
