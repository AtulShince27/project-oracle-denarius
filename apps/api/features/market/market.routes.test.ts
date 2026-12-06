import request from 'supertest'
import type { Express } from 'express'
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { PROBLEM_JSON, makeApp } from '../../test/harness'
import { clearLogEvents, eventNames, readLogEvents } from '../../shared/logging/memorySink'

vi.mock('../../infrastructure/providers/yahoo', () => import('../../test/fakes/yahoo'))
vi.mock('../../infrastructure/providers/mfapi', () => import('../../test/fakes/mfapi'))

let app: Express
beforeAll(async () => {
  app = await makeApp()
})
beforeEach(() => clearLogEvents())

describe('GET /api/market/search', () => {
  it('returns stock results when the fund provider is down', async () => {
    const res = await request(app).get('/api/market/search').query({ q: 'apple' })
    expect(res.status).toBe(200)
    expect(res.body[0].symbol).toBe('AAPL')
    const failed = readLogEvents().find((e) => e.event === 'provider.request.failed')
    expect(failed).toMatchObject({ source: 'mfapi', code: 'UPSTREAM_UNAVAILABLE' })
  })

  it('rejects a missing query with field-level errors', async () => {
    const res = await request(app).get('/api/market/search')
    expect(res.status).toBe(400)
    expect(res.headers['content-type']).toMatch(PROBLEM_JSON)
    expect(res.body.code).toBe('VALIDATION_FAILED')
    expect(res.body.errors.fieldErrors.q).toBeDefined()
    expect(eventNames()).toContain('validation.input.failed')
  })
})

describe('GET /api/market/quote/:symbol', () => {
  it('logs a cache miss and provider call, then a cache hit', async () => {
    await request(app).get('/api/market/quote/msft').expect(200)
    expect(eventNames()).toEqual(expect.arrayContaining(['cache.lookup.miss', 'provider.request.succeeded']))
    const call = readLogEvents().find((e) => e.event === 'provider.request.succeeded')
    expect(call).toMatchObject({ source: 'yahoo', operation: 'quote', symbol: 'MSFT' })
    clearLogEvents()
    await request(app).get('/api/market/quote/MSFT').expect(200)
    expect(eventNames()).toContain('cache.lookup.hit')
    expect(eventNames()).not.toContain('provider.request.started')
  })

  it.each([
    ['NOPE', 404, 'SYMBOL_NOT_FOUND'],
    ['BROKEN', 502, 'UPSTREAM_BAD_RESPONSE'],
    ['TIMEOUT', 504, 'UPSTREAM_TIMEOUT'],
  ])('%s → %d %s', async (symbol, status, code) => {
    const res = await request(app).get(`/api/market/quote/${symbol}`)
    expect(res.status).toBe(status)
    expect(res.body.code).toBe(code)
  })
})

describe('GET /api/market/history/:symbol', () => {
  it('validates the range', async () => {
    const res = await request(app).get('/api/market/history/AAPL').query({ range: '7y' })
    expect(res.status).toBe(400)
    expect(res.body.code).toBe('VALIDATION_FAILED')
  })

  it('returns bars for a valid range', async () => {
    const res = await request(app).get('/api/market/history/AAPL').query({ range: '1y' })
    expect(res.status).toBe(200)
    expect(res.body.length).toBeGreaterThan(0)
  })
})

describe('GET /api/market/overview', () => {
  it('returns every overview row even when quotes fail', async () => {
    const res = await request(app).get('/api/market/overview')
    expect(res.status).toBe(200)
    expect(res.body).toHaveLength(8)
  })
})
