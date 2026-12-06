import { Link } from 'react-router-dom'
import { PATHS } from '../../constants/app'
import { COPY } from '../../constants/copy'
import { SearchBox } from '../search/SearchBox'

function CoinMark() {
  return (
    <svg viewBox="0 0 32 32" width="28" height="28" aria-hidden>
      <circle cx="16" cy="16" r="15" fill="var(--bronze)" />
      <circle cx="16" cy="16" r="12" fill="none" stroke="var(--paper)" strokeWidth="1" strokeDasharray="1 1.6" />
      <text
        x="16"
        y="21.5"
        textAnchor="middle"
        fontSize="14"
        fill="var(--paper)"
        fontFamily="Young Serif, Georgia, serif"
      >
        D
      </text>
    </svg>
  )
}

export function TopBar() {
  return (
    <header className="topbar">
      <Link to={PATHS.home} className="wordmark" aria-label={COPY.homeLabel}>
        <CoinMark />
        <span>{COPY.appName}</span>
      </Link>
      <SearchBox />
    </header>
  )
}
