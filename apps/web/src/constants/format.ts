import { MS_PER_DAY, MS_PER_HOUR, MS_PER_MINUTE, MS_PER_SECOND } from '@ft/constants'

/** At or above this, drop the decimals (₹1,23,457 rather than ₹1,23,456.78). */
export const LARGE_AMOUNT = 100_000

/** Indian number units. */
export const CRORE = 1e7
export const LAKH_CRORE = 1e12

/** Changes smaller than this (in percent) read as flat. */
export const FLAT_EPSILON = 0.05

export const DASH = '—'

export const TIME_AGO = {
  minute: MS_PER_MINUTE / MS_PER_SECOND,
  hour: MS_PER_HOUR / MS_PER_SECOND,
  day: MS_PER_DAY / MS_PER_SECOND,
  week: (7 * MS_PER_DAY) / MS_PER_SECOND,
} as const

export const DATE_FORMAT: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }
