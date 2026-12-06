import request from 'supertest'
import type { Express } from 'express'
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Analysis } from '@ft/types'
import { makeApp } from '../../test/harness'
import { clearLogEvents, readLogEvents } from '../../shared/logging/memorySink'

vi.mock('../../infrastructure/providers/yahoo', () => import('../../test/fakes/yahoo'))
vi.mock('../../infrastructure/providers/mfapi', () => import('../../test/fakes/mfapi'))

let app: Express
beforeAll(async () => {
  app = await makeApp()
})
beforeEach(() => clearLogEvents())

describe('GET /api/analysis/:symbol', () => {
  it('returns signal, indicators and track record against the S&P 500', async () => {
    const res = await request(app).get('/api/analysis/aapl')
    expect(res.status).toBe(200)
    const a = res.body as Analysis
    expect(a.symbol).toBe('AAPL')
    expect(a.benchmark).toBe('^GSPC')
    expect(a.signal.components.map((c) => c.key)).toContain('relative')
    expect(a.indicators.sma200).not.toBeNull()
    expect(a.trackRecord.buckets).toHaveLength(5)
    const done = readLogEvents().find((e) => e.event === 'analysis.compute.succeeded')
    expect(done).toMatchObject({ symbol: 'AAPL', outcome: 'ok' })
    expect(typeof done?.durationMs).toBe('number')
  })

  it('too little history → 422 INSUFFICIENT_HISTORY', async () => {
    const res = await request(app).get('/api/analysis/SHORT')
    expect(res.status).toBe(422)
    expect(res.body.code).toBe('INSUFFICIENT_HISTORY')
    expect(res.body.detail).toMatch(/30 sessions/)
  })

  it('provider timeout → 504 and one error log line', async () => {
    const res = await request(app).get('/api/analysis/TIMEOUT')
    expect(res.status).toBe(504)
    const handled = readLogEvents().filter((e) => e.event === 'http.request.failed')
    expect(handled).toHaveLength(1)
    expect(handled[0]).toMatchObject({ code: 'UPSTREAM_TIMEOUT' })
  })
})
