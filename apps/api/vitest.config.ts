import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    env: { NODE_ENV: 'test', LOG_LEVEL: 'debug', LOG_TO_FILE: 'false' },
    // Every spy is undone after each test, so one test's mocks never leak into the next.
    restoreMocks: true,
    coverage: {
      provider: 'v8',
      reporter: ['text-summary', 'lcov'],
      include: ['**/*.ts'],
      exclude: ['**/*.test.ts', 'vitest.config.ts', 'server.ts', '_legacy/**', 'data/**', 'coverage/**'],
    },
  },
})
