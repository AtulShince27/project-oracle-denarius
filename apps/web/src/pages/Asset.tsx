import { Link, useParams } from 'react-router-dom'
import { ANALYSIS_RANGE, CURRENCY } from '@ft/constants'
import { errorMessage } from '../api/client'
import { useAnalysis, useHistory, useNews, useQuote } from '../api/hooks'
import { AssetHeader } from '../components/asset/AssetHeader'
import { IndicatorTable } from '../components/asset/IndicatorTable'
import { InsightPanel } from '../components/asset/InsightPanel'
import { KeyFacts } from '../components/asset/KeyFacts'
import { NewsList } from '../components/asset/NewsList'
import { PriceChart } from '../components/chart/PriceChart'
import { Notice, Panel, Skeleton } from '../components/common/Panel'
import { SignalPanels } from '../components/signal/SignalPanel'
import { PATHS } from '../constants/app'
import { COPY } from '../constants/copy'

const P = COPY.asset.panels

function MainColumn({ symbol }: { symbol: string }) {
  const quote = useQuote(symbol)
  const history = useHistory(symbol, ANALYSIS_RANGE)
  const analysis = useAnalysis(symbol)
  const news = useNews(symbol)
  const currency = quote.data?.currency ?? CURRENCY.USD
  return (
    <div className="main-col">
      <Panel>
        {history.isLoading && (
          <div className="chart-placeholder">
            <Skeleton lines={1} />
          </div>
        )}
        {history.isError && <Notice tone="error">{errorMessage(history.error)}</Notice>}
        {history.data && quote.data && <PriceChart history={history.data} currency={currency} />}
      </Panel>
      {quote.data && (
        <Panel title={P.keyFacts}>
          <KeyFacts quote={quote.data} ind={analysis.data?.indicators} />
        </Panel>
      )}
      <Panel title={P.indicators}>
        {analysis.isLoading && <Skeleton />}
        {analysis.data && <IndicatorTable ind={analysis.data.indicators} currency={currency} />}
        {analysis.isError && <p className="muted">{COPY.asset.indicatorsNeedHistory}</p>}
      </Panel>
      <Panel title={P.headlines}>
        <NewsList items={news.data} isLoading={news.isLoading} error={news.error} />
      </Panel>
    </div>
  )
}

/** One asset: chart, facts, indicators, headlines, the signal coin and the AI brief. */
export function Asset() {
  const symbol = decodeURIComponent(useParams().symbol ?? '')
  const quote = useQuote(symbol)
  const analysis = useAnalysis(symbol)

  if (quote.isError) {
    const back = (
      <Link className="btn" to={PATHS.home}>
        {COPY.asset.backToWatchlist}
      </Link>
    )
    return (
      <div className="page">
        <Notice tone="error" action={back}>
          {errorMessage(quote.error)}
        </Notice>
      </div>
    )
  }

  return (
    <div className="page asset">
      <AssetHeader symbol={symbol} quote={quote.data} />
      <div className="asset-grid">
        <MainColumn symbol={symbol} />
        <aside className="side-col">
          <SignalPanels analysis={analysis.data} isLoading={analysis.isLoading} error={analysis.error} />
          <InsightPanel symbol={symbol} />
        </aside>
      </div>
    </div>
  )
}
