import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { analysis } from '../../test/fixtures'
import { SignalCoin } from './SignalCoin'

describe('SignalCoin', () => {
  it('announces the score and label to screen readers', () => {
    render(<SignalCoin signal={analysis().signal} />)
    expect(screen.getByRole('img', { name: 'Timing score 34 of 100: Accumulate' })).toBeInTheDocument()
    expect(screen.getByText('+34')).toBeInTheDocument()
  })

  it('colours the label by tone', () => {
    const signal = { ...analysis().signal, score: -60, label: 'AVOID' as const }
    render(<SignalCoin signal={signal} />)
    expect(screen.getByText('Avoid new entry')).toHaveClass('down')
    expect(screen.getByText('-60')).toBeInTheDocument()
  })
})
