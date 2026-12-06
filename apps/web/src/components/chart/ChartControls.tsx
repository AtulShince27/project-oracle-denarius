import { CHART_RANGES } from '@ft/constants'
import { COPY } from '../../constants/copy'
import { usePrefs } from '../../store/prefs'

/** Range picker and the moving-average toggle; both persist between visits. */
export function ChartControls() {
  const { chartRange, setChartRange, showAverages, toggleAverages } = usePrefs()
  return (
    <div className="chart-controls">
      <div className="seg" role="radiogroup" aria-label={COPY.chart.range}>
        {CHART_RANGES.map((r) => (
          <button key={r.key} role="radio" aria-checked={chartRange === r.key} onClick={() => setChartRange(r.key)}>
            {r.label}
          </button>
        ))}
      </div>
      <label className="toggle">
        <input type="checkbox" checked={showAverages} onChange={toggleAverages} />
        {COPY.chart.averages}
      </label>
    </div>
  )
}
