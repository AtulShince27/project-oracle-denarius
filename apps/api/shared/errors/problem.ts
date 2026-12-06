import type { ProblemDetails } from '@ft/types'
import { ERROR_CATALOGUE, PROBLEM_TYPE_PREFIX, type ErrorCode } from '../../constants/errors'
import { isAppError } from './AppError'

const kebab = (code: ErrorCode) => code.toLowerCase().replaceAll('_', '-')

export interface ProblemContext {
  instance?: string
  requestId?: string
}

/** Turns any thrown value into an RFC 9457 body. Unknown errors never leak their message. */
export function toProblem(err: unknown, ctx: ProblemContext): ProblemDetails {
  const code: ErrorCode = isAppError(err) ? err.code : 'INTERNAL'
  const entry = ERROR_CATALOGUE[code]
  const body: ProblemDetails = {
    type: `${PROBLEM_TYPE_PREFIX}${kebab(code)}`,
    title: entry.title,
    status: entry.status,
    detail: isAppError(err) ? err.message : entry.title,
    code,
  }
  if (ctx.instance) body.instance = ctx.instance
  if (ctx.requestId) body.requestId = ctx.requestId
  if (isAppError(err) && err.errors !== undefined) body.errors = err.errors
  return body
}
