import { describe, expect, it } from 'vitest'

import { dispatchWorkflow, type DispatchRequest } from './dispatch'
import { TriggerError } from './errors'

const REQUEST: DispatchRequest = {
  token: 'test-token-not-real',
  repository: 'owner/repo',
  workflow: 'nse-update.yml',
  ref: 'main',
  run: 'evening',
}

type Call = { url: string; init: RequestInit }

function fakeFetch(statuses: (number | Error)[]) {
  const calls: Call[] = []
  const fetchFn = async (url: string, init: RequestInit): Promise<Response> => {
    calls.push({ url, init })
    const next = statuses[Math.min(calls.length - 1, statuses.length - 1)]
    if (next instanceof Error) throw next
    return new Response(null, { status: next })
  }
  return { calls, fetchFn }
}

const noWait = async () => {}

describe('dispatchWorkflow', () => {
  it('asks GitHub to start the workflow on the ref with the run name as its input', async () => {
    const { calls, fetchFn } = fakeFetch([204])
    const result = await dispatchWorkflow(REQUEST, { fetchFn, sleep: noWait })
    expect(result.attempts).toBe(1)
    expect(calls).toHaveLength(1)
    expect(calls[0].url).toBe('https://api.github.com/repos/owner/repo/actions/workflows/nse-update.yml/dispatches')
    expect(calls[0].init.method).toBe('POST')
    expect(JSON.parse(String(calls[0].init.body))).toEqual({ ref: 'main', inputs: { run: 'evening' } })
    const headers = new Headers(calls[0].init.headers)
    expect(headers.get('authorization')).toBe('Bearer test-token-not-real')
    expect(headers.get('accept')).toBe('application/vnd.github+json')
    expect(headers.get('x-github-api-version')).toBe('2022-11-28')
    expect(headers.get('user-agent')).toContain('oracle-denarius')
  })

  it('accepts the 200 GitHub sends when it returns the new run', async () => {
    const { fetchFn } = fakeFetch([200])
    await expect(dispatchWorkflow(REQUEST, { fetchFn, sleep: noWait })).resolves.toEqual({ attempts: 1, status: 200 })
  })

  it('tries again when GitHub is briefly down, and succeeds', async () => {
    const { calls, fetchFn } = fakeFetch([503, new TypeError('network'), 204])
    const result = await dispatchWorkflow(REQUEST, { fetchFn, sleep: noWait })
    expect(result).toEqual({ attempts: 3, status: 204 })
    expect(calls).toHaveLength(3)
  })

  it('gives up after three attempts with GITHUB_UNAVAILABLE', async () => {
    const { calls, fetchFn } = fakeFetch([502])
    const error = await dispatchWorkflow(REQUEST, { fetchFn, sleep: noWait }).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(TriggerError)
    expect((error as TriggerError).code).toBe('GITHUB_UNAVAILABLE')
    expect(calls).toHaveLength(3)
  })

  it('reports no status when the last attempts got no answer at all', async () => {
    const { fetchFn } = fakeFetch([503, new TypeError('network')])
    const error = await dispatchWorkflow(REQUEST, { fetchFn, sleep: noWait }).catch((e: unknown) => e)
    expect((error as TriggerError).code).toBe('GITHUB_UNAVAILABLE')
    expect((error as TriggerError).status).toBeUndefined()
  })

  it('treats a rate limit as worth retrying', async () => {
    const { calls, fetchFn } = fakeFetch([429, 204])
    await dispatchWorkflow(REQUEST, { fetchFn, sleep: noWait })
    expect(calls).toHaveLength(2)
  })

  it.each([
    [401, 'GITHUB_AUTH_FAILED'],
    [403, 'GITHUB_AUTH_FAILED'],
    [404, 'GITHUB_NOT_FOUND'],
    [422, 'GITHUB_REJECTED'],
  ])('stops at once on %i, which a retry cannot fix (%s)', async (status, code) => {
    const { calls, fetchFn } = fakeFetch([status])
    const error = await dispatchWorkflow(REQUEST, { fetchFn, sleep: noWait }).catch((e: unknown) => e)
    expect((error as TriggerError).code).toBe(code)
    expect((error as TriggerError).status).toBe(status)
    expect(calls).toHaveLength(1)
  })

  it('waits longer before each retry', async () => {
    const waits: number[] = []
    const { fetchFn } = fakeFetch([503, 503, 204])
    await dispatchWorkflow(REQUEST, { fetchFn, sleep: async (ms) => void waits.push(ms) })
    expect(waits).toHaveLength(2)
    expect(waits[1]).toBeGreaterThan(waits[0])
  })
})
