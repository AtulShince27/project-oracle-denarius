import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import type { Express } from 'express'

/**
 * Builds the app with an isolated watchlist directory. Call vi.mock for the
 * providers in the test file first (see test/fakes).
 */
export async function makeApp(): Promise<Express> {
  process.env.DATA_DIR = mkdtempSync(path.join(tmpdir(), 'od-test-'))
  delete process.env.ANTHROPIC_API_KEY
  const { createApp } = await import('../app')
  return createApp()
}

export const PROBLEM_JSON = /application\/problem\+json/
