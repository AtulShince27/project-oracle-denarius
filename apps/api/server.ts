import { env } from './config/env'
import { logger } from './config/logger'
import { LOG_EVENTS } from './constants/logEvents'
import { createApp } from './app'
import { insightsEnabled } from './features/insights/insights.service'

const SHUTDOWN_GRACE_MS = 5_000

const server = createApp().listen(env.PORT, () => {
  logger.info(
    {
      event: LOG_EVENTS.app.started,
      port: env.PORT,
      env: env.NODE_ENV,
      marketData: env.MARKET_DATA,
      aiBriefs: insightsEnabled(),
      logDir: env.LOG_TO_FILE ? env.LOG_DIR : null,
      quantUrl: env.QUANT_URL,
    },
    `Oracle Denarius API listening on :${env.PORT}`,
  )
})

const shutdown = (signal: string) => {
  logger.info({ event: LOG_EVENTS.app.stopping, signal }, 'Shutting down')
  server.close(() => process.exit(0))
  setTimeout(() => process.exit(1), SHUTDOWN_GRACE_MS).unref()
}
process.on('SIGINT', () => shutdown('SIGINT'))
process.on('SIGTERM', () => shutdown('SIGTERM'))
