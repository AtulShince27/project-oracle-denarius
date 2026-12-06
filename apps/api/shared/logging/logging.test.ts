import { beforeEach, describe, expect, it } from 'vitest'
import { LOG_EVENTS } from '../../constants/logEvents'
import { AppError } from '../errors'
import { logger } from '../../config/logger'
import { getLog, getRequestId, runWithLog } from './context'
import { clearLogEvents, readLogEvents } from './memorySink'
import { timed } from './timed'

beforeEach(() => clearLogEvents())

describe('timed', () => {
  it('logs start and success with duration and fields', async () => {
    const out = await timed(
      LOG_EVENTS.provider,
      { source: 'yahoo', operation: 'quote', symbol: 'AAPL' },
      async () => 42,
    )
    expect(out).toBe(42)
    const [start, done] = readLogEvents()
    expect(start).toMatchObject({ event: 'provider.request.started', source: 'yahoo', symbol: 'AAPL' })
    expect(done).toMatchObject({ event: 'provider.request.succeeded', outcome: 'ok', operation: 'quote' })
    expect(typeof done.durationMs).toBe('number')
  })

  it('logs failure with the error code and rethrows', async () => {
    await expect(
      timed(LOG_EVENTS.provider, { source: 'mfapi' }, async () => {
        throw new AppError('UPSTREAM_TIMEOUT', 'MFAPI timed out')
      }),
    ).rejects.toThrow('MFAPI timed out')
    const failed = readLogEvents().find((e) => e.event === 'provider.request.failed')
    expect(failed).toMatchObject({ outcome: 'error', code: 'UPSTREAM_TIMEOUT', source: 'mfapi' })
  })

  it('codes unexpected failures as INTERNAL', async () => {
    await expect(timed(LOG_EVENTS.store.read, {}, async () => Promise.reject(new Error('disk')))).rejects.toThrow()
    expect(readLogEvents().at(-1)).toMatchObject({ event: 'store.read.failed', code: 'INTERNAL' })
  })
})

describe('request context', () => {
  it('falls back to the process logger outside a request', () => {
    expect(getLog()).toBe(logger)
    expect(getRequestId()).toBeUndefined()
  })

  it('exposes the request logger and id inside a request, across awaits', async () => {
    const child = logger.child({ reqId: 'req-7' })
    await runWithLog(child, 'req-7', async () => {
      await new Promise((r) => setTimeout(r, 1))
      expect(getLog()).toBe(child)
      expect(getRequestId()).toBe('req-7')
      getLog().info({ event: 'test.context.ok' })
    })
    expect(readLogEvents().at(-1)).toMatchObject({ event: 'test.context.ok', reqId: 'req-7' })
  })
})

describe('redaction', () => {
  it('never writes credentials', () => {
    logger.info({ event: 'test.redact', req: { headers: { authorization: 'Bearer secret', cookie: 'sid=1' } } })
    const line = JSON.stringify(readLogEvents().at(-1))
    expect(line).not.toContain('secret')
    expect(line).not.toContain('sid=1')
  })
})
