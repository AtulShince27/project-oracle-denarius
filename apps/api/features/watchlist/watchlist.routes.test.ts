import request from 'supertest'
import type { Express } from 'express'
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import type { WatchlistItem, WatchlistRow } from '@ft/types'
import { makeApp } from '../../test/harness'
import { clearLogEvents, eventNames, readLogEvents } from '../../shared/logging/memorySink'

vi.mock('../../infrastructure/providers/yahoo', () => import('../../test/fakes/yahoo'))
vi.mock('../../infrastructure/providers/mfapi', () => import('../../test/fakes/mfapi'))

let app: Express
beforeAll(async () => {
  app = await makeApp()
})
beforeEach(() => clearLogEvents())

describe('watchlist', () => {
  it('starts from the seed list and logs the file read', async () => {
    const res = await request(app).get('/api/watchlist')
    expect(res.status).toBe(200)
    expect((res.body as WatchlistItem[]).some((i) => i.symbol === 'AAPL')).toBe(true)
    const read = readLogEvents().find((e) => e.event === 'store.read.succeeded')
    expect(read).toMatchObject({ source: 'watchlist-file' })
  })

  it('adds, enriches with per-row degradation, and removes', async () => {
    await request(app).post('/api/watchlist').send({ symbol: 'broken', name: 'Broken Co' }).expect(201)
    expect(eventNames()).toContain('store.write.succeeded')

    const rows = (await request(app).get('/api/watchlist/rows')).body as WatchlistRow[]
    const broken = rows.find((r) => r.symbol === 'BROKEN')
    expect(broken?.quote).toBeNull()
    expect(broken?.error).toBeTruthy()
    const aapl = rows.find((r) => r.symbol === 'AAPL')
    expect(aapl?.signal).not.toBeNull()
    expect(aapl?.sparkline).toHaveLength(63)

    const after = (await request(app).delete('/api/watchlist/BROKEN')).body as WatchlistItem[]
    expect(after.some((i) => i.symbol === 'BROKEN')).toBe(false)
  })

  it('rejects an invalid body with field errors', async () => {
    const res = await request(app).post('/api/watchlist').send({ symbol: '' })
    expect(res.status).toBe(400)
    expect(res.body.code).toBe('VALIDATION_FAILED')
    expect(res.body.errors.fieldErrors).toHaveProperty('name')
  })
})

describe('insights', () => {
  it('reports AI briefs as off without an API key', async () => {
    expect((await request(app).get('/api/insights/status')).body.enabled).toBe(false)
    const res = await request(app).post('/api/insights/AAPL')
    expect(res.status).toBe(503)
    expect(res.body.code).toBe('FEATURE_DISABLED')
  })
})
