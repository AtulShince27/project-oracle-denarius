import { afterEach, describe, expect, it, vi } from 'vitest'

import config from '../wrangler.json'
import { CRON_RUNS } from './constants'
import worker, { type Env, handleScheduled } from './index'

const ENV: Env = {
  GITHUB_DISPATCH_TOKEN: 'test-token-not-real',
  GITHUB_REPOSITORY: 'owner/repo',
  WORKFLOW_FILE: 'nse-update.yml',
  WORKFLOW_REF: 'main',
}

function logLines(spy: { mock: { calls: unknown[][] } }): Record<string, unknown>[] {
  return spy.mock.calls.map((call) => JSON.parse(String(call[0])) as Record<string, unknown>)
}

afterEach(() => vi.restoreAllMocks())

describe('the schedule', () => {
  it('fires at 20:00 and 23:00 IST on weekdays and 09:10 IST on the 1st (times in UTC)', () => {
    expect(CRON_RUNS).toEqual({ '30 14 * * 1-5': 'evening', '30 17 * * 1-5': 'late', '40 3 1 * *': 'holidays' })
  })

  it('is the schedule wrangler deploys', () => {
    expect(new Set(config.triggers.crons)).toEqual(new Set(Object.keys(CRON_RUNS)))
    expect(config.triggers.crons).toHaveLength(Object.keys(CRON_RUNS).length)
  })
})

describe('handleScheduled', () => {
  it('starts the run its cron names and logs that it did, without the token', async () => {
    const log = vi.spyOn(console, 'log').mockImplementation(() => {})
    const fetchFn = vi.fn(async () => new Response(null, { status: 204 }))
    await handleScheduled('30 14 * * 1-5', ENV, { fetchFn, sleep: async () => {} })
    const body = JSON.parse(String((fetchFn.mock.calls[0] as unknown as [string, RequestInit])[1].body))
    expect(body.inputs).toEqual({ run: 'evening' })
    const [line] = logLines(log)
    expect(line).toMatchObject({ event: 'trigger.dispatch.succeeded', run: 'evening', status: 204, attempts: 1 })
    expect(String(line.msg)).toContain('evening')
    expect(JSON.stringify(log.mock.calls)).not.toContain('test-token-not-real')
  })

  it('logs a failure with its code and fails the invocation, so Cloudflare marks it failed', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    const fetchFn = vi.fn(async () => new Response(null, { status: 401 }))
    await expect(handleScheduled('30 17 * * 1-5', ENV, { fetchFn, sleep: async () => {} })).rejects.toMatchObject({
      code: 'GITHUB_AUTH_FAILED',
    })
    const [line] = logLines(error)
    expect(line).toMatchObject({
      event: 'trigger.dispatch.failed',
      run: 'late',
      code: 'GITHUB_AUTH_FAILED',
      status: 401,
    })
    expect(JSON.stringify(error.mock.calls)).not.toContain('test-token-not-real')
  })

  it('refuses a cron it does not know, before calling GitHub', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const fetchFn = vi.fn()
    await expect(handleScheduled('0 0 * * *', ENV, { fetchFn, sleep: async () => {} })).rejects.toMatchObject({
      code: 'TRIGGER_UNKNOWN_CRON',
    })
    expect(fetchFn).not.toHaveBeenCalled()
  })

  it('refuses to run without its token', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const fetchFn = vi.fn()
    await expect(
      handleScheduled('30 14 * * 1-5', { ...ENV, GITHUB_DISPATCH_TOKEN: '' }, { fetchFn, sleep: async () => {} }),
    ).rejects.toMatchObject({ code: 'TRIGGER_MISSING_TOKEN' })
    expect(fetchFn).not.toHaveBeenCalled()
  })
})

describe('the Worker', () => {
  it('hands each scheduled event to handleScheduled and keeps the work alive until it ends', async () => {
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(null, { status: 204 })),
    )
    const waits: Promise<unknown>[] = []
    const ctx = { waitUntil: (p: Promise<unknown>) => void waits.push(p) } as unknown as ExecutionContext
    worker.scheduled({ cron: '40 3 1 * *' } as ScheduledController, ENV, ctx)
    expect(waits).toHaveLength(1)
    await waits[0]
    vi.unstubAllGlobals()
  })
})
