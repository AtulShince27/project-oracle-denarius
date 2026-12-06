import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { COPY } from '../../constants/copy'
import { renderWithProviders } from '../../test/render'
import { server } from '../../test/server'
import { SearchBox } from './SearchBox'

const typeInto = async (text: string) => {
  const user = userEvent.setup()
  const box = screen.getByRole('combobox', { name: COPY.search.label })
  await user.type(box, text)
  return { user, box }
}

describe('SearchBox', () => {
  it('lists stocks and funds after typing two letters', async () => {
    renderWithProviders(<SearchBox />)
    await typeInto('rel')
    expect(await screen.findByRole('option', { name: /Reliance Industries/ })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /Scheme 122639/ })).toBeInTheDocument()
  })

  it('opens the highlighted result with the keyboard', async () => {
    renderWithProviders(<SearchBox />)
    const { user } = await typeInto('rel')
    await screen.findByRole('option', { name: /Reliance/ })
    await user.keyboard('{ArrowDown}{Enter}')
    expect(await screen.findByText('asset page')).toBeInTheDocument()
  })

  it('says when nothing matches', async () => {
    server.use(http.get('/api/market/search', () => HttpResponse.json([])))
    renderWithProviders(<SearchBox />)
    await typeInto('zzz')
    expect(await screen.findByText(COPY.search.noMatches('zzz'))).toBeInTheDocument()
  })

  it('focuses on "/" from anywhere', async () => {
    renderWithProviders(<SearchBox />)
    await userEvent.setup().keyboard('/')
    await waitFor(() => expect(screen.getByRole('combobox')).toHaveFocus())
  })
})
