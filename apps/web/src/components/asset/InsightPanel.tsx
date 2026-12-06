import Markdown from 'react-markdown'
import type { InsightResponse } from '@ft/types'
import { errorMessage } from '../../api/client'
import { useInsight, useInsightStatus } from '../../api/hooks'
import { COPY } from '../../constants/copy'
import { timeAgo } from '../../lib/format'
import { Notice, Panel, Skeleton } from '../common/Panel'

const C = COPY.insight
const BRIEF_SKELETON_LINES = 5

function buttonText(pending: boolean, hasBrief: boolean) {
  if (pending) return C.writing
  return hasBrief ? C.rewrite : C.write
}

function Brief({ brief }: { brief: InsightResponse }) {
  return (
    <article className="brief">
      <Markdown>{brief.text}</Markdown>
      <p className="fine">{C.written(timeAgo(brief.generatedAt), brief.model)}</p>
    </article>
  )
}

/** Claude's plain-English explanation of the signal; off unless the API has a key. */
export function InsightPanel({ symbol }: { symbol: string }) {
  const status = useInsightStatus()
  const insight = useInsight()
  const enabled = status.data?.enabled === true
  const current = insight.data?.symbol === symbol ? insight.data : undefined
  const idle = enabled && !current && !insight.isPending && !insight.isError

  const action = enabled && (
    <button className="btn" onClick={() => insight.mutate(symbol)} disabled={insight.isPending}>
      {buttonText(insight.isPending, Boolean(current))}
    </button>
  )

  return (
    <Panel title={C.title} aside={action}>
      {status.isSuccess && !enabled && <p className="muted">{C.off}</p>}
      {idle && <p className="muted">{C.intro}</p>}
      {insight.isPending && <Skeleton lines={BRIEF_SKELETON_LINES} />}
      {insight.isError && <Notice tone="error">{errorMessage(insight.error)}</Notice>}
      {current && <Brief brief={current} />}
    </Panel>
  )
}
