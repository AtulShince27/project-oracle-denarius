import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { COPY } from '../../constants/copy'
import { renderWithProviders } from '../../test/render'
import { problem, server } from '../../test/server'
import { InsightPanel } from './InsightPanel'

describe('InsightPanel', () => {
  it('tells the user how to turn AI briefs on', async () => {
    renderWithProviders(<InsightPanel symbol="AAPL" />)
    expect(await screen.findByText(/ANTHROPIC_API_KEY/)).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('writes and renders a brief when enabled', async () => {
    server.use(
      http.get('/api/insights/status', () => HttpResponse.json({ enabled: true })),
      http.post('/api/insights/:symbol', () =>
        HttpResponse.json({
          symbol: 'AAPL',
          model: 'claude-x',
          generatedAt: new Date().toISOString(),
          text: '### Bottom line\nSteady.',
        }),
      ),
    )
    renderWithProviders(<InsightPanel symbol="AAPL" />)
    await userEvent.setup().click(await screen.findByRole('button', { name: COPY.insight.write }))
    expect(await screen.findByRole('heading', { name: 'Bottom line' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: COPY.insight.rewrite })).toBeInTheDocument()
  })

  it('shows a rate-limit error from the API', async () => {
    server.use(
      http.get('/api/insights/status', () => HttpResponse.json({ enabled: true })),
      http.post('/api/insights/:symbol', () => problem(429, 'RATE_LIMITED', 'Too many requests; try again later')),
    )
    renderWithProviders(<InsightPanel symbol="AAPL" />)
    await userEvent.setup().click(await screen.findByRole('button', { name: COPY.insight.write }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many requests')
  })
})
