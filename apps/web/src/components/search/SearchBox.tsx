import { COPY } from '../../constants/copy'
import { SearchResults } from './SearchResults'
import { useSearchBox } from './useSearchBox'

/** Search across stocks, ETFs, indices and mutual funds; "/" focuses it from anywhere. */
export function SearchBox() {
  const { inputRef, nav, ...s } = useSearchBox()
  const inputId = `${s.listId}-input`
  return (
    <div className="search">
      <label htmlFor={inputId} className="sr-only">
        {COPY.search.label}
      </label>
      <input
        ref={inputRef}
        id={inputId}
        type="search"
        role="combobox"
        aria-expanded={s.showList}
        aria-controls={s.listId}
        aria-activedescendant={s.activeId}
        autoComplete="off"
        placeholder={COPY.search.placeholder}
        value={s.text}
        onChange={s.onChange}
        onFocus={s.onFocus}
        onBlur={s.onBlur}
        onKeyDown={nav.onKeyDown}
      />
      {s.showList && (
        <SearchResults
          id={s.listId}
          query={s.query}
          results={s.results}
          active={nav.active}
          isFetching={s.isFetching}
          isError={s.isError}
          onPick={s.go}
          onHover={nav.setActive}
        />
      )}
    </div>
  )
}
