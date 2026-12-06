import type { ReactNode } from 'react'
import { COPY } from '../../constants/copy'
import { SKELETON } from './constants'

export function Panel({
  title,
  aside,
  children,
  className = '',
}: {
  title?: ReactNode
  aside?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`panel ${className}`}>
      {(title || aside) && (
        <header className="panel-head">
          {title && <h2>{title}</h2>}
          {aside}
        </header>
      )}
      {children}
    </section>
  )
}

/** A message box; `error` is announced to screen readers as an alert. */
export function Notice({
  tone = 'info',
  children,
  action,
}: {
  tone?: 'info' | 'error'
  children: ReactNode
  action?: ReactNode
}) {
  return (
    <div className={`notice ${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      <p>{children}</p>
      {action}
    </div>
  )
}

export function Skeleton({ lines = SKELETON.defaultLines }: { lines?: number }) {
  return (
    <div className="skeleton" aria-busy="true" aria-label={COPY.loading}>
      {Array.from({ length: lines }, (_, i) => (
        <span key={i} style={{ width: `${SKELETON.firstWidthPct - i * SKELETON.stepPct}%` }} />
      ))}
    </div>
  )
}
