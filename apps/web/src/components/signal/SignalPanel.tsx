import type { Analysis } from '@ft/types'
import { BENCHMARK_NAME } from '@ft/constants'
import { errorMessage } from '../../api/client'
import { COPY } from '../../constants/copy'
import { shortDate } from '../../lib/format'
import { Notice, Panel, Skeleton } from '../common/Panel'
import { SignalBreakdown } from './SignalBreakdown'
import { SignalCoin } from './SignalCoin'
import { TrackRecordTable } from './TrackRecordTable'

const SIGNAL_SKELETON_LINES = 6

interface Props {
  analysis?: Analysis
  isLoading: boolean
  error: unknown
}

/** The coin, its breakdown and the track record; or why there is no signal. */
export function SignalPanels({ analysis, isLoading, error }: Props) {
  const benchmark = analysis?.benchmark ? BENCHMARK_NAME[analysis.benchmark] : undefined
  return (
    <>
      <Panel title={COPY.asset.panels.signal} className="signal-panel">
        {isLoading && <Skeleton lines={SIGNAL_SKELETON_LINES} />}
        {Boolean(error) && <Notice tone="error">{errorMessage(error)}</Notice>}
        {analysis && (
          <>
            <SignalCoin signal={analysis.signal} />
            <SignalBreakdown signal={analysis.signal} />
            {benchmark && <p className="fine">{COPY.asset.benchmarkNote(benchmark, shortDate(analysis.asOf))}</p>}
          </>
        )}
      </Panel>
      {analysis && (
        <Panel title={COPY.asset.panels.trackRecord}>
          <TrackRecordTable tr={analysis.trackRecord} />
        </Panel>
      )}
    </>
  )
}
