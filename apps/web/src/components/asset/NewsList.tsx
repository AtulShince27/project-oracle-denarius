import type { NewsItem } from '@ft/types'
import { errorMessage } from '../../api/client'
import { NEWS_SHOWN } from '../../constants/app'
import { COPY } from '../../constants/copy'
import { timeAgo } from '../../lib/format'
import { Notice, Skeleton } from '../common/Panel'

const NEWS_SKELETON_LINES = 4

export function NewsList({ items, isLoading, error }: { items?: NewsItem[]; isLoading: boolean; error: unknown }) {
  if (isLoading) return <Skeleton lines={NEWS_SKELETON_LINES} />
  if (error) return <Notice tone="error">{errorMessage(error)}</Notice>
  if (!items?.length) return <p className="muted">{COPY.asset.noHeadlines}</p>
  return (
    <ul className="news">
      {items.slice(0, NEWS_SHOWN).map((n) => (
        <li key={n.url}>
          <a href={n.url} target="_blank" rel="noreferrer noopener">
            {n.title}
          </a>
          <span className="news-meta">
            {n.publisher}
            {n.publishedAt && `, ${timeAgo(n.publishedAt)}`}
          </span>
        </li>
      ))}
    </ul>
  )
}
