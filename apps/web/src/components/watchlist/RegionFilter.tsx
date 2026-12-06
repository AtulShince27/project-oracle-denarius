import { COPY } from '../../constants/copy'
import { usePrefs, type RegionFilter as Region } from '../../store/prefs'

const REGIONS: Region[] = ['ALL', 'IN', 'US']

export function RegionFilter() {
  const { region, setRegion } = usePrefs()
  return (
    <div className="seg" role="radiogroup" aria-label={COPY.watchlist.marketFilter}>
      {REGIONS.map((r) => (
        <button key={r} role="radio" aria-checked={region === r} onClick={() => setRegion(r)}>
          {COPY.regions[r]}
        </button>
      ))}
    </div>
  )
}
