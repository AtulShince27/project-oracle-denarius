import { Area, CartesianGrid, ComposedChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { PricePoint } from '@ft/types'
import { usePrefs } from '../../store/prefs'
import { ChartControls } from './ChartControls'
import { averageLines, tooltipProps, xAxisProps, yAxisProps } from './chartParts'
import { CHART, DAY_TICK_RANGES, TICK_FORMAT } from './constants'
import { useChartData } from './useChartData'

/** Price area with optional 50/200-day averages. `history` is the 5-year series. */
export function PriceChart({ history, currency }: { history: PricePoint[]; currency: string }) {
  const { chartRange, showAverages } = usePrefs()
  const data = useChartData(history, chartRange)
  const up = data.length > 1 && data[data.length - 1].close >= data[0].close
  const tone = up ? 'var(--up)' : 'var(--down)'
  const tickFormat = DAY_TICK_RANGES.includes(chartRange) ? TICK_FORMAT.day : TICK_FORMAT.month

  return (
    <div className="chart">
      <ChartControls />
      <div className="chart-canvas">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={CHART.margin}>
            <defs>
              <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={tone} stopOpacity={CHART.fillTopOpacity} />
                <stop offset="100%" stopColor={tone} stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="var(--rule)" vertical={false} />
            <XAxis {...xAxisProps(tickFormat)} />
            <YAxis {...yAxisProps(currency)} />
            <Tooltip {...tooltipProps(currency)} />
            <Area
              type="monotone"
              dataKey="close"
              stroke={tone}
              strokeWidth={CHART.lineWidth}
              fill="url(#fill)"
              isAnimationActive={false}
            />
            {showAverages && averageLines()}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
