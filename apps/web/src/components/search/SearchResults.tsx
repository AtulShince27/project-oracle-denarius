import type { SearchResult } from '@ft/types'
import { ASSET_KIND_LABEL, MF_PREFIX } from '@ft/constants'
import { COPY } from '../../constants/copy'

interface Props {
  id: string
  query: string
  results: SearchResult[]
  active: number
  isFetching: boolean
  isError: boolean
  onPick: (symbol: string) => void
  onHover: (index: number) => void
}

function StatusLine({
  query,
  count,
  isFetching,
  isError,
}: {
  query: string
  count: number
  isFetching: boolean
  isError: boolean
}) {
  if (isError) return <li className="search-empty">{COPY.search.unavailable}</li>
  if (isFetching && !count) return <li className="search-empty">{COPY.search.searching}</li>
  if (!isFetching && !count) return <li className="search-empty">{COPY.search.noMatches(query)}</li>
  return null
}

const idLabel = (r: SearchResult) =>
  r.kind === 'MUTUALFUND' ? COPY.search.scheme(r.symbol.slice(MF_PREFIX.length)) : r.symbol

/** The search dropdown: an ARIA listbox controlled by the SearchBox combobox. */
export function SearchResults({ id, query, results, active, isFetching, isError, onPick, onHover }: Props) {
  return (
    <ul id={id} role="listbox" className="search-list">
      <StatusLine query={query} count={results.length} isFetching={isFetching} isError={isError} />
      {results.map((r, i) => (
        <li
          key={r.symbol}
          id={`${id}-${i}`}
          role="option"
          aria-selected={i === active}
          className={i === active ? 'active' : ''}
          onMouseDown={(e) => {
            e.preventDefault()
            onPick(r.symbol)
          }}
          onMouseEnter={() => onHover(i)}
        >
          <span className="search-name">{r.name}</span>
          <span className="search-meta">
            {idLabel(r)}
            <span className={`region r-${r.region}`}>{r.region === 'OTHER' ? r.exchange : r.region}</span>
            <span>{ASSET_KIND_LABEL[r.kind]}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}
