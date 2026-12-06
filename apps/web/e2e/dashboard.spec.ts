import { expect, test } from '@playwright/test'
import { COPY } from '../src/constants/copy'
import { SEEDED_COUNT } from './constants'

const W = COPY.watchlist

test.describe('dashboard', () => {
  test('shows the seeded watchlist ranked by signal, with the demo banner', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1, name: W.title })).toBeVisible()
    await expect(page.getByRole('status').filter({ hasText: COPY.demoBanner })).toBeVisible()
    await expect(page.getByText(W.count(SEEDED_COUNT))).toBeVisible()
    await expect(page.getByRole('rowheader')).toHaveCount(SEEDED_COUNT)
  })

  test('filters by market', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('rowheader')).toHaveCount(SEEDED_COUNT)
    await page.getByRole('radio', { name: COPY.regions.US }).click()
    const us = page.getByRole('rowheader')
    await expect(us.first()).toBeVisible()
    expect(await us.count()).toBeLessThan(SEEDED_COUNT)
    await page.getByRole('radio', { name: COPY.regions.ALL }).click()
    await expect(page.getByRole('rowheader')).toHaveCount(SEEDED_COUNT)
  })

  test('unknown routes offer a way home', async ({ page }) => {
    await page.goto('/no/such/page')
    await expect(page.getByRole('heading', { name: COPY.notFound.title })).toBeVisible()
    await page.getByRole('link', { name: COPY.notFound.link }).click()
    await expect(page).toHaveURL('/')
  })
})
