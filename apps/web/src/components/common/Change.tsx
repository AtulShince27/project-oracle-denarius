import { PERCENT } from '@ft/constants'
import { direction, percent } from '../../lib/format'

/** A signed percentage change, coloured up / down / flat. `fraction` means 0.05 = 5%. */
export function Change({ value, fraction = false }: { value: number | null | undefined; fraction?: boolean }) {
  const inPercent = fraction && value != null ? value * PERCENT : value
  return <span className={`chg ${direction(inPercent)}`}>{percent(value, { fraction })}</span>
}
