import { rm } from 'node:fs/promises'
import { E2E_DATA_DIR } from './constants'

/** Start every run from the seeded watchlist. */
export default async function globalSetup() {
  await rm(E2E_DATA_DIR, { recursive: true, force: true })
}
