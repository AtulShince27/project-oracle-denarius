import { randomUUID } from 'node:crypto'
import { pinoHttp } from 'pino-http'
import { LOG_EVENTS, REQUEST_ID_HEADER } from '../../constants/logEvents'
import { SERVER_ERROR_STATUS } from '../../constants/errors'
import { logger } from '../../config/logger'

const CLIENT_ERROR_STATUS = 400
const MAX_REQUEST_ID_LENGTH = 128
const SAFE_REQUEST_ID = /^[\w.-]+$/

/** Express rewrites `url` inside routers; the original path is what people search logs for. */
const originalUrl = (req: { url?: string; originalUrl?: string }) => req.originalUrl ?? req.url ?? ''

/** Accept a caller's request id only if it is short and plain; otherwise mint one. */
function requestId(header: string | string[] | undefined): string {
  const value = Array.isArray(header) ? header[0] : header
  return value && value.length <= MAX_REQUEST_ID_LENGTH && SAFE_REQUEST_ID.test(value) ? value : randomUUID()
}

/**
 * Attaches `req.log` (with `reqId`) and writes one `http.request.completed`
 * line per request with status and response time. Echoes the id back in the
 * `x-request-id` header so a browser error can be matched to server logs.
 */
export const httpLogger = pinoHttp({
  logger,
  genReqId: (req, res) => {
    const id = requestId(req.headers[REQUEST_ID_HEADER])
    res.setHeader(REQUEST_ID_HEADER, id)
    return id
  },
  customAttributeKeys: { reqId: 'reqId', responseTime: 'durationMs' },
  // Bind only the request id to req.log, so every line a request emits carries it.
  quietReqLogger: true,
  customLogLevel: (_req, res, err) => {
    if (err || res.statusCode >= SERVER_ERROR_STATUS) return 'error'
    if (res.statusCode >= CLIENT_ERROR_STATUS) return 'warn'
    return 'info'
  },
  customSuccessObject: (_req, res, value) => ({
    ...value,
    event: LOG_EVENTS.http.completed,
    status: res.statusCode,
  }),
  customErrorObject: (_req, res, _err, value) => ({
    ...value,
    event: LOG_EVENTS.http.completed,
    status: res.statusCode,
  }),
  customSuccessMessage: (req, res) => `${req.method} ${originalUrl(req)} → ${res.statusCode}`,
  customErrorMessage: (req, res) => `${req.method} ${originalUrl(req)} → ${res.statusCode}`,
  serializers: {
    req: (req) => ({ method: req.method, url: originalUrl(req) }),
    res: (res) => ({ statusCode: res.statusCode }),
  },
})
