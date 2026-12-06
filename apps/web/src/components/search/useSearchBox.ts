import { useId, useRef, useState, type ChangeEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useSearch } from '../../api/hooks'
import { PATHS, SEARCH } from '../../constants/app'
import { useDebounced } from '../../hooks/useDebounced'
import { useHotkeyFocus } from '../../hooks/useHotkeyFocus'
import { useSearchNavigation } from './useSearchNavigation'

/** State and handlers behind the search box: debounced query, results, keyboard navigation. */
export function useSearchBox() {
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const query = useDebounced(text, SEARCH.debounceMs)
  const search = useSearch(query)
  const results = search.data ?? []
  const navigate = useNavigate()
  const listId = useId()
  const inputRef = useRef<HTMLInputElement>(null)
  useHotkeyFocus(inputRef, SEARCH.hotkey)

  const go = (symbol: string) => {
    setOpen(false)
    setText('')
    inputRef.current?.blur()
    // Navigation errors surface through the router's error boundary; nothing to await here.
    void navigate(PATHS.assetOf(symbol))
  }
  const showList = open && query.trim().length >= SEARCH.minLength
  const nav = useSearchNavigation(
    showList ? results.length : 0,
    (i) => go(results[i].symbol),
    () => setOpen(false),
  )

  const onChange = (e: ChangeEvent<HTMLInputElement>) => {
    setText(e.target.value)
    setOpen(true)
    nav.reset()
  }
  const activeId = showList && results[nav.active] ? `${listId}-${nav.active}` : undefined

  return {
    text,
    query,
    results,
    listId,
    inputRef,
    showList,
    nav,
    activeId,
    go,
    onChange,
    isFetching: search.isFetching,
    isError: search.isError,
    onFocus: () => setOpen(true),
    onBlur: () => setTimeout(() => setOpen(false), SEARCH.blurCloseMs),
  }
}
