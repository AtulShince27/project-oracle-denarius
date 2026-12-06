import { useState, type KeyboardEvent } from 'react'

/** Arrow-key highlight, Enter to pick and Escape to close, for a list of `count` options. */
export function useSearchNavigation(count: number, onPick: (index: number) => void, onClose: () => void) {
  const [active, setActive] = useState(0)

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => Math.min(a + 1, count - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => Math.max(a - 1, 0))
    } else if (e.key === 'Enter' && active < count) {
      onPick(active)
    } else if (e.key === 'Escape') {
      onClose()
    }
  }

  return { active, setActive, reset: () => setActive(0), onKeyDown }
}
