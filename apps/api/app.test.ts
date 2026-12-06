import request from 'supertest'
import type { Express } from 'express'
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { PROBLEM_JSON, makeApp } from './test/harness'
import { clearLogEvents, readLogEvents } from './shared/logging/memorySink'

vi.mock('./infrastructure/providers/yahoo', () => import('./test/fakes/yahoo'))
vi.mock('./infrastructure/providers/mfapi', () => import('./test/fakes/mfapi'))

let app: Express
beforeAll(async () => {
  app = await makeApp()
})
beforeEach(() => clearLogEvents())

describe('health', () => {
  it('reports ok and the quant service status without failing when it is down', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new Error('ECONNREFUSED'))
    const res = await request(app).get('/api/health')
    expect(res.status).toBe(200)
    expect(res.body).toMatchObject({ status: 'ok', marketData: 'live', quant: { status: 'down' } })
  })

  it('reports the quant service up when it answers', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(JSON.stringify({ status: 'ok' })))
    const res = await request(app).get('/api/health')
    expect(res.body.quant.status).toBe('up')
  })

  it('forwards the request id to the quant service so both logs join up', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(JSON.stringify({ status: 'ok' })))
    await request(app).get('/api/health').set('x-request-id', 'trace-1')
    const init = fetchSpy.mock.lastCall?.[1] as RequestInit
    expect(init.headers).toMatchObject({ 'x-request-id': 'trace-1' })
  })
})

describe('request ids and request logs', () => {
  it('echoes a caller-supplied request id and logs completion with it', async () => {
    const res = await request(app).get('/api/health').set('x-request-id', 'abc-123')
    expect(res.headers['x-request-id']).toBe('abc-123')
    const done = readLogEvents().find((e) => e.event === 'http.request.completed')
    expect(done).toMatchObject({ reqId: 'abc-123' })
  })

  it('generates a request id when none is sent', async () => {
    const res = await request(app).get('/api/health')
    expect(res.headers['x-request-id']).toMatch(/^[0-9a-f-]{36}$/)
  })
})

describe('errors', () => {
  it('unknown route → 404 problem+json with request id', async () => {
    const res = await request(app).get('/api/nope')
    expect(res.status).toBe(404)
    expect(res.headers['content-type']).toMatch(PROBLEM_JSON)
    expect(res.body).toMatchObject({
      status: 404,
      code: 'ROUTE_NOT_FOUND',
      instance: '/api/nope',
      type: 'urn:oracle-denarius:problem:route-not-found',
    })
    expect(res.body.requestId).toBe(res.headers['x-request-id'])
    expect(readLogEvents().some((e) => e.event === 'http.request.rejected' && e.code === 'ROUTE_NOT_FOUND')).toBe(true)
  })

  it('malformed JSON body → 400 MALFORMED_JSON', async () => {
    const res = await request(app).post('/api/watchlist').set('content-type', 'application/json').send('{"symbol":')
    expect(res.status).toBe(400)
    expect(res.body.code).toBe('MALFORMED_JSON')
  })

  it('disallowed browser origin → 403 ORIGIN_NOT_ALLOWED', async () => {
    const res = await request(app).get('/api/health').set('origin', 'https://evil.example')
    expect(res.status).toBe(403)
    expect(res.body.code).toBe('ORIGIN_NOT_ALLOWED')
  })
})
