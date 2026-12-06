import { DASH } from '../../constants/format'
import { SPARKLINE } from './constants'

/** SVG polyline points for `values` scaled into the sparkline box. */
export function sparkPoints(values: number[], width: number, height: number): string {
  const min = Math.min(...values)
  const span = Math.max(...values) - min || 1
  const usable = height - SPARKLINE.padding * 2
  return values
    .map((v, i) => {
      const x = (i / (values.length - 1)) * width
      const y = height - SPARKLINE.padding - ((v - min) / span) * usable
      return `${x.toFixed(SPARKLINE.decimals)},${y.toFixed(SPARKLINE.decimals)}`
    })
    .join(' ')
}

export function Sparkline({
  values,
  width = SPARKLINE.width,
  height = SPARKLINE.height,
}: {
  values: number[]
  width?: number
  height?: number
}) {
  if (values.length < 2) return <span className="muted">{DASH}</span>
  const tone = values[values.length - 1] >= values[0] ? 'up' : 'down'
  return (
    <svg className={`spark ${tone}`} width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden>
      <polyline points={sparkPoints(values, width, height)} fill="none" />
    </svg>
  )
}
