import { lazy, Suspense } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import { useHealth } from './api/hooks'
import { Skeleton } from './components/common/Panel'
import { TopBar } from './components/layout/TopBar'
import { MarketStrip } from './components/market/MarketStrip'
import { PATHS } from './constants/app'
import { COPY } from './constants/copy'
import { Dashboard } from './pages/Dashboard'

// The asset page carries the charting library; load it on demand.
const Asset = lazy(() => import('./pages/Asset').then((m) => ({ default: m.Asset })))

const PAGE_SKELETON_LINES = 6

function DemoBanner() {
  const health = useHealth()
  if (health.data?.marketData !== 'demo') return null
  return (
    <p className="demo-banner" role="status">
      {COPY.demoBanner}
    </p>
  )
}

function NotFound() {
  return (
    <div className="page">
      <h1>{COPY.notFound.title}</h1>
      <p>
        <Link to={PATHS.home}>{COPY.notFound.link}</Link>
      </p>
    </div>
  )
}

export function App() {
  const lazyFallback = (
    <div className="page">
      <Skeleton lines={PAGE_SKELETON_LINES} />
    </div>
  )
  return (
    <>
      <a className="skip" href="#main">
        {COPY.skipLink}
      </a>
      <TopBar />
      <DemoBanner />
      <MarketStrip />
      <main id="main">
        <Routes>
          <Route path={PATHS.home} element={<Dashboard />} />
          <Route
            path={PATHS.asset}
            element={
              <Suspense fallback={lazyFallback}>
                <Asset />
              </Suspense>
            }
          />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </>
  )
}
