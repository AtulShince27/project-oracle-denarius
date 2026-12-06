import { errorMessage } from '../api/client'
import { useWatchlistMutations, useWatchlistRows } from '../api/hooks'
import { Notice, Panel, Skeleton } from '../components/common/Panel'
import { RegionFilter } from '../components/watchlist/RegionFilter'
import { WatchlistTable } from '../components/watchlist/WatchlistTable'
import { rankRows } from '../components/watchlist/rank'
import { COPY } from '../constants/copy'
import { usePrefs } from '../store/prefs'

const W = COPY.watchlist
const TABLE_SKELETON_LINES = 6

/** The watchlist ranked by timing score, filterable by market. */
export function Dashboard() {
  const { data, isLoading, error, refetch, isFetching } = useWatchlistRows()
  const { remove } = useWatchlistMutations()
  const region = usePrefs((s) => s.region)
  const rows = rankRows(data ?? [], region)

  const refresh = (
    <button className="btn ghost" onClick={() => void refetch()} disabled={isFetching}>
      {isFetching ? W.refreshing : W.refresh}
    </button>
  )
  const retry = (
    <button className="btn" onClick={() => void refetch()}>
      {W.tryAgain}
    </button>
  )

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>{W.title}</h1>
          <p className="lede">{W.lede}</p>
        </div>
        <RegionFilter />
      </header>
      <Panel aside={refresh} title={data ? W.count(rows.length) : W.loading}>
        {isLoading && <Skeleton lines={TABLE_SKELETON_LINES} />}
        {Boolean(error) && (
          <Notice tone="error" action={retry}>
            {errorMessage(error)}
          </Notice>
        )}
        {data && !rows.length && <p className="empty">{W.empty}</p>}
        {rows.length > 0 && (
          <WatchlistTable
            rows={rows}
            onRemove={(s) => remove.mutate(s)}
            removing={remove.isPending ? remove.variables : undefined}
          />
        )}
      </Panel>
      <p className="fine disclaimer">{W.disclaimer}</p>
    </div>
  )
}
