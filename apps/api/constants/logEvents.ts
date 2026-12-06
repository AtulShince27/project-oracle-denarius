/**
 * Every log event name the API emits, as `domain.action.outcome`.
 * Search the logs for these strings; never type an event name inline.
 */
export interface TimedEvent {
  started: string
  succeeded: string
  failed: string
}

const timedEvent = (base: string): TimedEvent => ({
  started: `${base}.started`,
  succeeded: `${base}.succeeded`,
  failed: `${base}.failed`,
})

export const LOG_EVENTS = {
  app: {
    started: 'app.server.started',
    stopping: 'app.server.stopping',
    configInvalid: 'app.config.invalid',
  },
  http: {
    completed: 'http.request.completed',
    failed: 'http.request.failed',
    rejected: 'http.request.rejected',
  },
  validation: {
    passed: 'validation.input.passed',
    failed: 'validation.input.failed',
  },
  cache: {
    hit: 'cache.lookup.hit',
    miss: 'cache.lookup.miss',
    joined: 'cache.lookup.joined',
  },
  provider: timedEvent('provider.request'),
  store: {
    read: timedEvent('store.read'),
    write: timedEvent('store.write'),
  },
  analysis: timedEvent('analysis.compute'),
  insight: timedEvent('insight.generate'),
  quant: timedEvent('quant.health'),
  watchlist: { rowDegraded: 'watchlist.row.degraded' },
} as const

/** Log field names shared with the Python service (services/quant). */
export const LOG_FIELDS = {
  event: 'event',
  requestId: 'reqId',
  durationMs: 'durationMs',
  source: 'source',
  outcome: 'outcome',
  code: 'code',
} as const

export const OUTCOME = { ok: 'ok', error: 'error' } as const

/** Paths pino blanks out before writing a line. */
export const LOG_REDACT_PATHS = [
  'req.headers.authorization',
  'req.headers.cookie',
  'res.headers["set-cookie"]',
  '*.apiKey',
  '*.token',
  '*.password',
]

export const REQUEST_ID_HEADER = 'x-request-id'
