import type { PricePoint } from '@ft/types'
import { HALF, MS_PER_DAY } from '@ft/constants'
import { seededRandom } from '../../shared/utils/random'
import { toIsoDate } from '../../shared/utils/symbols'

const DEFAULT_SEED = 42
const DEFAULT_START_PRICE = 100
const START_DATE = Date.parse('2020-01-01T00:00:00Z')

/** Deterministic random walk for tests: `drift` per step, `vol` max daily move. */
export function makeSeries(
  n: number,
  drift: number,
  vol = 0.01,
  seed = DEFAULT_SEED,
  start = DEFAULT_START_PRICE,
): PricePoint[] {
  const rand = seededRandom(seed)
  const out: PricePoint[] = []
  let price = start
  for (let i = 0; i < n; i++) {
    price *= 1 + drift + (rand() - HALF) * 2 * vol
    const date = toIsoDate(new Date(START_DATE + i * MS_PER_DAY))
    out.push({ date, open: price, high: price, low: price, close: price, volume: 1000 })
  }
  return out
}
