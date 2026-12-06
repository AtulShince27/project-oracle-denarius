import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { COPY } from '../constants/copy'
import { problem, server } from '../test/server'
import { api, errorMessage } from './client'

describe('errorMessage', () => {
  it('shows the problem detail from the API', async () => {
    server.use(http.get('/api/market/quote/:symbol', () => problem(404, 'SYMBOL_NOT_FOUND', 'No market data for XYZ')))
    const err = await api.quote('XYZ').catch((e: unknown) => e)
    expect(errorMessage(err)).toBe('No market data for XYZ')
  })

  it('explains an unreachable API', async () => {
    server.use(http.get('/api/market/quote/:symbol', () => HttpResponse.error()))
    const err = await api.quote('XYZ').catch((e: unknown) => e)
    expect(errorMessage(err)).toBe(COPY.errors.apiUnreachable)
  })

  it('falls back to the status for non-problem errors', async () => {
    server.use(http.get('/api/market/quote/:symbol', () => new HttpResponse('oops', { status: 500 })))
    const err = await api.quote('XYZ').catch((e: unknown) => e)
    expect(errorMessage(err)).toBe(COPY.errors.requestFailed(500))
  })
})

describe('api', () => {
  it('URL-encodes symbols', async () => {
    let seen = ''
    server.use(
      http.get('/api/analysis/:symbol', ({ params }) => {
        seen = String(params.symbol)
        return HttpResponse.json({})
      }),
    )
    await api.analysis('MF:122639')
    expect(seen).toBe('MF:122639')
  })
})
