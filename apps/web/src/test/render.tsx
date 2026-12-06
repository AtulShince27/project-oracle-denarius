import type { ReactElement } from 'react'
import { render } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

/** Renders `ui` with a fresh query client and a router at `path`. */
export function renderWithProviders(ui: ReactElement, { path = '/', route = '*' } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path={route} element={ui} />
          <Route path="/asset/:symbol" element={<p>asset page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
