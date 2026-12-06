import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Change } from './Change'
import { SignalPill } from './SignalPill'
import { Sparkline, sparkPoints } from './Sparkline'

describe('common components', () => {
  it('Change colours by direction', () => {
    render(<Change value={-1.2} />)
    expect(screen.getByText('-1.2%')).toHaveClass('down')
  })

  it('Change converts fractions', () => {
    render(<Change value={0.034} fraction />)
    expect(screen.getByText('+3.4%')).toHaveClass('up')
  })

  it('SignalPill signs positive scores', () => {
    render(<SignalPill score={40} label="ACCUMULATE" />)
    expect(screen.getByText('+40')).toBeInTheDocument()
    expect(screen.getByTitle('Timing score 40')).toHaveClass('up')
  })

  it('Sparkline needs at least two points', () => {
    const { container } = render(<Sparkline values={[1]} />)
    expect(container.querySelector('svg')).toBeNull()
  })

  it('sparkPoints spans the box edge to edge', () => {
    const pts = sparkPoints([1, 3], 100, 20).split(' ')
    expect(pts[0]).toBe('0.0,18.0')
    expect(pts[1]).toBe('100.0,2.0')
  })
})
