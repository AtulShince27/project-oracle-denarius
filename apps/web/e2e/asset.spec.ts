import { expect, test } from '@playwright/test'
import { COPY } from '../src/constants/copy'
import { E2E_ASSETS } from './constants'

const A = COPY.asset

test.describe('asset page', () => {
  test('opening a watchlist row shows its price, signal and indicators', async ({ page }) => {
    await page.goto('/')
    await page.getByRole('link', { name: new RegExp(E2E_ASSETS.seeded.name) }).click()
    await expect(page).toHaveURL(new RegExp(`/asset/${E2E_ASSETS.seeded.symbol}$`))
    await expect(page.getByRole('heading', { level: 1, name: E2E_ASSETS.seeded.name })).toBeVisible()
    await expect(page.getByRole('heading', { name: A.panels.signal })).toBeVisible()
    await expect(page.getByRole('heading', { name: A.panels.indicators })).toBeVisible()
    await expect(page.getByRole('heading', { name: A.panels.trackRecord })).toBeVisible()
    await expect(page.getByRole('button', { name: A.remove })).toBeVisible()
  })

  test('an unknown symbol explains the problem and links back', async ({ page }) => {
    await page.goto(`/asset/${E2E_ASSETS.unknown}`)
    await expect(page.getByRole('alert')).toBeVisible()
    await page.getByRole('link', { name: A.backToWatchlist }).click()
    await expect(page).toHaveURL('/')
  })
})
