import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { COPY } from '../constants/copy'
import { renderWithProviders } from '../test/render'
import { problem, server } from '../test/server'
import { Asset } from './Asset'

const renderAsset = (symbol = 'RELIANCE.NS') =>
  renderWithProviders(<Asset />, { path: `/a/${encodeURIComponent(symbol)}`, route: '/a/:symbol' })

describe('Asset page', () => {
  it('shows the quote, the signal coin and its reasons', async () => {
    renderAsset()
    expect(await screen.findByRole('heading', { level: 1, name: 'Reliance Industries Limited' })).toBeInTheDocument()
    expect(screen.getByText('₹2,900.50')).toBeInTheDocument()
    expect(await screen.findByRole('img', { name: /Timing score 34/ })).toBeInTheDocument()
    expect(screen.getByText('Price is 11.5% above its 200-day average')).toBeInTheDocument()
    expect(screen.getByText(COPY.asset.benchmarkNote('the Nifty 50', '4/12/2026'))).toBeInTheDocument()
  })

  it('adds the asset to the watchlist', async () => {
    let added: unknown
    server.use(
      http.post('/api/watchlist', async ({ request }) => {
        added = await request.json()
        return HttpResponse.json([], { status: 201 })
      }),
    )
    renderAsset()
    await userEvent.setup().click(await screen.findByRole('button', { name: COPY.asset.add }))
    await expect.poll(() => added).toEqual({ symbol: 'RELIANCE.NS', name: 'Reliance Industries Limited' })
  })

  it('marks thin track-record buckets', async () => {
    renderAsset()
    const thin = await screen.findByRole('row', { name: /Strong accumulate 12/ })
    expect(thin).toHaveClass('thin')
  })

  it('explains an unknown symbol', async () => {
    server.use(http.get('/api/market/quote/:symbol', () => problem(404, 'SYMBOL_NOT_FOUND', 'No market data for NOPE')))
    renderAsset('NOPE')
    expect(await screen.findByRole('alert')).toHaveTextContent('No market data for NOPE')
    expect(screen.getByRole('link', { name: COPY.asset.backToWatchlist })).toHaveAttribute('href', '/')
  })

  it('shows why there is no signal when history is too short', async () => {
    server.use(
      http.get('/api/analysis/:symbol', () => problem(422, 'INSUFFICIENT_HISTORY', 'NEW has 30 sessions of history')),
    )
    renderAsset('NEW')
    expect(await screen.findByText('NEW has 30 sessions of history')).toBeInTheDocument()
  })
})
