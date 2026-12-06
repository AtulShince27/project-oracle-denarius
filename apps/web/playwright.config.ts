import { defineConfig, devices } from '@playwright/test'
import { E2E_DATA_DIR, E2E_PORTS, E2E_TIMEOUTS, E2E_URLS } from './e2e/constants'

const CI_RETRIES = 2

/**
 * End-to-end tests run the real API (in offline demo mode) and the Vite dev server.
 * PW_CHROMIUM_PATH lets a machine use an already-installed Chromium; otherwise run
 * `pnpm --filter @ft/web exec playwright install chromium` once.
 */
export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.spec.ts',
  globalSetup: './e2e/global-setup.ts',
  timeout: E2E_TIMEOUTS.testMs,
  expect: { timeout: E2E_TIMEOUTS.expectMs },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? CI_RETRIES : 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  use: {
    baseURL: E2E_URLS.web,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        launchOptions: process.env.PW_CHROMIUM_PATH ? { executablePath: process.env.PW_CHROMIUM_PATH } : {},
      },
    },
  ],
  webServer: [
    {
      command: 'pnpm --filter @ft/api start',
      url: `${E2E_URLS.api}/api/health`,
      timeout: E2E_TIMEOUTS.serverStartMs,
      reuseExistingServer: false,
      env: {
        PORT: String(E2E_PORTS.api),
        MARKET_DATA: 'demo',
        DATA_DIR: E2E_DATA_DIR,
        LOG_TO_FILE: 'false',
        LOG_LEVEL: 'warn',
        CORS_ORIGIN: E2E_URLS.web,
      },
    },
    {
      command: `pnpm exec vite --port ${E2E_PORTS.web} --strictPort`,
      url: E2E_URLS.web,
      timeout: E2E_TIMEOUTS.serverStartMs,
      reuseExistingServer: false,
      env: { VITE_API_TARGET: E2E_URLS.api },
    },
  ],
})
