import { useEffect, type RefObject } from 'react'

const TYPING_TAGS = new Set(['INPUT', 'TEXTAREA', 'SELECT'])

/** Focuses `ref` when `key` is pressed anywhere outside a text field (like "/" in most terminals). */
export function useHotkeyFocus(ref: RefObject<HTMLElement | null>, key: string) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== key || TYPING_TAGS.has(document.activeElement?.tagName ?? '')) return
      e.preventDefault()
      ref.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [ref, key])
}
