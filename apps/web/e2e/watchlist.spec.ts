import { expect, test } from '@playwright/test'
import { COPY } from '../src/constants/copy'
import { E2E_ASSETS, SEEDED_COUNT } from './constants'

const { query, name } = E2E_ASSETS.searchable

test('search, add to the watchlist, then remove it again', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('rowheader')).toHaveCount(SEEDED_COUNT)

  // "/" focuses search from anywhere on the page.
  await page.keyboard.press('/')
  const search = page.getByRole('combobox', { name: COPY.search.label })
  await expect(search).toBeFocused()
  await search.fill(query)
  await page.getByRole('option', { name: new RegExp(name) }).click()

  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible()
  await page.getByRole('button', { name: COPY.asset.add }).click()
  await expect(page.getByRole('button', { name: COPY.asset.remove })).toBeVisible()

  await page.getByRole('link', { name: COPY.asset.crumb }).click()
  await expect(page.getByRole('rowheader')).toHaveCount(SEEDED_COUNT + 1)

  await page.getByRole('button', { name: COPY.watchlist.removeLabel(name) }).click()
  await expect(page.getByRole('rowheader')).toHaveCount(SEEDED_COUNT)
})
