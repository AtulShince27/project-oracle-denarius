import express from 'express'
import cors from 'cors'
import helmet from 'helmet'
import { corsOptions } from './config/cors'
import { JSON_BODY_LIMIT, ROUTES } from './constants/http'
import { analysisRouter } from './features/analysis/analysis.routes'
import { healthRouter } from './features/health/health.routes'
import { insightsRouter } from './features/insights/insights.routes'
import { marketRouter } from './features/market/market.routes'
import { newsRouter } from './features/news/news.routes'
import { watchlistRouter } from './features/watchlist/watchlist.routes'
import { requestContext } from './shared/logging/context'
import { errorHandler, notFound } from './shared/middlewares/errorHandler'
import { httpLogger } from './shared/middlewares/httpLogger'

/** App factory with no `listen`, so tests can mount it with supertest. */
export function createApp() {
  const app = express()
  app.disable('x-powered-by')
  // Logging first, so even rejected requests (CORS, bad JSON) carry a request id.
  app.use(httpLogger)
  app.use(requestContext)
  app.use(helmet())
  app.use(cors(corsOptions))
  app.use(express.json({ limit: JSON_BODY_LIMIT }))

  app.use(ROUTES.health, healthRouter)
  app.use(ROUTES.market, marketRouter)
  app.use(ROUTES.analysis, analysisRouter)
  app.use(ROUTES.news, newsRouter)
  app.use(ROUTES.insights, insightsRouter)
  app.use(ROUTES.watchlist, watchlistRouter)

  app.use(notFound)
  app.use(errorHandler)
  return app
}
