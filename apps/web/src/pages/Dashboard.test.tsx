import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http } from 'msw'
import { describe, expect, it } from 'vitest'
import { COPY } from '../constants/copy'
import { renderWithProviders } from '../test/render'
import { problem, server } from '../test/server'
import { Dashboard } from './Dashboard'

const assetNames = () =>
  within(screen.getByRole('table'))
    .getAllByRole('rowheader')
    .map((c) => c.textContent)

describe('Dashboard', () => {
  it('ranks rows by timing score, strongest first', async () => {
    renderWithProviders(<Dashboard />)
    await screen.findByRole('table')
    expect(assetNames()).toEqual([
      expect.stringContaining('RELIANCE.NS'),
      expect.stringContaining('TCS.NS'),
      expect.stringContaining('AAPL'),
    ])
    expect(screen.getByText(COPY.watchlist.count(3))).toBeInTheDocument()
  })

  it('filters by market', async () => {
    renderWithProviders(<Dashboard />)
    await screen.findByRole('table')
    await userEvent.setup().click(screen.getByRole('radio', { name: 'US' }))
    expect(assetNames()).toEqual([expect.stringContaining('AAPL')])
  })

  it('removes a row through the API', async () => {
    let removed = ''
    server.use(
      http.delete('/api/watchlist/:symbol', ({ params }) => {
        removed = String(params.symbol)
        return new Response('[]', { headers: { 'content-type': 'application/json' } })
      }),
    )
    renderWithProviders(<Dashboard />)
    await screen.findByRole('table')
    await userEvent.setup().click(screen.getByRole('button', { name: COPY.watchlist.removeLabel('AAPL name') }))
    await expect.poll(() => removed).toBe('AAPL')
  })

  it('shows the API error with a retry button', async () => {
    server.use(
      http.get('/api/watchlist/rows', () => problem(503, 'UPSTREAM_UNAVAILABLE', 'Yahoo Finance could not be reached')),
    )
    renderWithProviders(<Dashboard />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Yahoo Finance could not be reached')
    expect(screen.getByRole('button', { name: COPY.watchlist.tryAgain })).toBeInTheDocument()
  })

  it('invites the user to add assets when the list is empty', async () => {
    server.use(
      http.get('/api/watchlist/rows', () => new Response('[]', { headers: { 'content-type': 'application/json' } })),
    )
    renderWithProviders(<Dashboard />)
    expect(await screen.findByText(COPY.watchlist.empty)).toBeInTheDocument()
  })
})
