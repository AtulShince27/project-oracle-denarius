import { afterEach, describe, expect, it, vi } from 'vitest'
import { compact, direction, money, percent, plain, timeAgo } from './format'

describe('money', () => {
  it('uses Indian digit grouping for rupees and drops paise on large values', () => {
    expect(money(123456.78, 'INR')).toBe('₹1,23,457')
    expect(money(2900.5, 'INR')).toBe('₹2,900.50')
  })

  it('formats dollars with cents', () => {
    expect(money(189.3, 'USD')).toBe('$189.30')
  })

  it('shows a dash for missing values', () => {
    expect(money(null, 'USD')).toBe('—')
    expect(money(Number.NaN, 'USD')).toBe('—')
  })
})

describe('percent', () => {
  it('signs and converts fractions', () => {
    expect(percent(0.123)).toBe('+12.3%')
    expect(percent(-0.05)).toBe('-5.0%')
  })

  it('accepts values already in percent', () => {
    expect(percent(2.5, { fraction: false })).toBe('+2.5%')
  })

  it('never prints a negative zero', () => {
    expect(percent(-0.0001)).toBe('0.0%')
  })

  it('can drop the sign and decimals', () => {
    expect(percent(0.6, { signed: false, digits: 0 })).toBe('60%')
  })
})

describe('direction', () => {
  it.each([
    [1.2, 'up'],
    [-0.4, 'down'],
    [0.01, 'flat'],
    [null, 'flat'],
  ] as const)('%s → %s', (v, d) => expect(direction(v)).toBe(d))
})

describe('compact', () => {
  it('reads Indian market caps in crore and lakh crore', () => {
    expect(compact(19_600_000_000_000, 'INR')).toBe('₹19.60 L Cr')
    expect(compact(450_000_000_000, 'INR')).toBe('₹45000 Cr')
  })

  it('uses compact notation for dollars', () => {
    expect(compact(3_100_000_000_000, 'USD')).toBe('$3.10T')
  })
})

describe('plain', () => {
  it('formats with fixed decimals', () => {
    expect(plain(24.567, 1)).toBe('24.6')
    expect(plain(null)).toBe('—')
  })
})

describe('timeAgo', () => {
  afterEach(() => vi.useRealTimers())

  it('reads minutes, hours and days', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-07T12:00:00Z'))
    expect(timeAgo('2026-12-07T11:30:00Z')).toBe('30 min ago')
    expect(timeAgo('2026-12-07T09:00:00Z')).toBe('3 h ago')
    expect(timeAgo('2026-12-05T12:00:00Z')).toBe('2 d ago')
    expect(timeAgo(null)).toBe('')
  })
})
