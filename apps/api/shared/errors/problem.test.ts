import { describe, expect, it } from 'vitest'
import { ERROR_CATALOGUE, PROBLEM_TYPE_PREFIX } from '../../constants/errors'
import { AppError, isAppError } from './AppError'
import { toProblem } from './problem'

describe('AppError', () => {
  it('takes its status and title from the catalogue', () => {
    const err = new AppError('SYMBOL_NOT_FOUND', 'No market data for XYZ')
    expect(err.status).toBe(404)
    expect(err.title).toBe(ERROR_CATALOGUE.SYMBOL_NOT_FOUND.title)
    expect(err.message).toBe('No market data for XYZ')
    expect(isAppError(err)).toBe(true)
    expect(isAppError(new Error('plain'))).toBe(false)
  })

  it('falls back to the catalogue title when no detail is given', () => {
    expect(new AppError('RATE_LIMITED').message).toBe(ERROR_CATALOGUE.RATE_LIMITED.title)
  })

  it('keeps the original cause for logging', () => {
    const cause = new Error('socket hang up')
    expect(new AppError('UPSTREAM_UNAVAILABLE', 'Yahoo unreachable', { cause }).cause).toBe(cause)
  })
})

describe('error catalogue', () => {
  it('uses only standard client and server error statuses', () => {
    const allowed = [400, 403, 404, 409, 422, 429, 500, 502, 503, 504]
    Object.values(ERROR_CATALOGUE).forEach((e) => expect(allowed).toContain(e.status))
  })
})

describe('toProblem', () => {
  it('builds an RFC 9457 body', () => {
    const body = toProblem(new AppError('INSUFFICIENT_HISTORY', 'Only 30 sessions'), {
      instance: '/api/analysis/NEW',
      requestId: 'req-1',
    })
    expect(body).toEqual({
      type: `${PROBLEM_TYPE_PREFIX}insufficient-history`,
      title: ERROR_CATALOGUE.INSUFFICIENT_HISTORY.title,
      status: 422,
      detail: 'Only 30 sessions',
      instance: '/api/analysis/NEW',
      code: 'INSUFFICIENT_HISTORY',
      requestId: 'req-1',
    })
  })

  it('attaches validation issues', () => {
    const body = toProblem(new AppError('VALIDATION_FAILED', undefined, { errors: { q: ['Required'] } }), {})
    expect(body.errors).toEqual({ q: ['Required'] })
  })

  it('hides internals of unexpected errors', () => {
    const body = toProblem(new Error('db password is hunter2'), { instance: '/x' })
    expect(body.status).toBe(500)
    expect(body.code).toBe('INTERNAL')
    expect(JSON.stringify(body)).not.toContain('hunter2')
  })
})
