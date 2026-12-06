import type { ErrorRequestHandler, RequestHandler } from 'express'
import { PROBLEM_CONTENT_TYPE, SERVER_ERROR_STATUS } from '../../constants/errors'
import { LOG_EVENTS } from '../../constants/logEvents'
import { AppError, isAppError, toProblem } from '../errors'

export const notFound: RequestHandler = (req, _res, next) => {
  next(new AppError('ROUTE_NOT_FOUND', `No route for ${req.method} ${req.path}`))
}

/** Express's body parser marks bad JSON with this `type`. */
const BODY_PARSE_FAILED = 'entity.parse.failed'

function normalise(err: unknown): unknown {
  if ((err as { type?: string })?.type === BODY_PARSE_FAILED) {
    return new AppError('MALFORMED_JSON', 'The request body could not be parsed as JSON', { cause: err })
  }
  return err
}

/**
 * The one place errors are logged and turned into RFC 9457 responses.
 * 5xx: `http.request.failed` at error level with the full error.
 * 4xx: `http.request.rejected` at warn level with code and detail only.
 */
export const errorHandler: ErrorRequestHandler = (rawErr, req, res, _next) => {
  const err = normalise(rawErr)
  const body = toProblem(err, { instance: req.originalUrl, requestId: String(req.id) })
  const fields = { code: body.code, status: body.status, detail: body.detail }
  if (body.status >= SERVER_ERROR_STATUS) {
    req.log.error({ event: LOG_EVENTS.http.failed, ...fields, err }, body.title)
  } else {
    const cause = isAppError(err) ? undefined : err
    req.log.warn({ event: LOG_EVENTS.http.rejected, ...fields, cause }, body.title)
  }
  res.status(body.status).type(PROBLEM_CONTENT_TYPE).json(body)
}
