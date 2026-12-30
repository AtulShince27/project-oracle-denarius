// The trigger's error catalogue: one code per failure kind, with the fix in its message.

export const ERROR_CATALOGUE = {
  TRIGGER_UNKNOWN_CRON: 'This cron is not in CRON_RUNS; keep src/constants.ts and wrangler.json in step.',
  TRIGGER_MISSING_TOKEN: 'GITHUB_DISPATCH_TOKEN is not set: run `wrangler secret put GITHUB_DISPATCH_TOKEN`.',
  GITHUB_AUTH_FAILED: 'GitHub refused the token: it may have expired or lack Actions: write on this repository.',
  GITHUB_NOT_FOUND: 'GitHub found no such repository or workflow: check GITHUB_REPOSITORY and WORKFLOW_FILE.',
  GITHUB_REJECTED: 'GitHub rejected the request: the ref or the run input may not match nse-update.yml.',
  GITHUB_UNAVAILABLE: 'GitHub did not answer after every attempt; the backup schedule will still run.',
} as const

export type ErrorCode = keyof typeof ERROR_CATALOGUE

export class TriggerError extends Error {
  readonly code: ErrorCode
  readonly status?: number

  constructor(code: ErrorCode, options: { status?: number; cause?: unknown } = {}) {
    super(ERROR_CATALOGUE[code], { cause: options.cause })
    this.name = 'TriggerError'
    this.code = code
    this.status = options.status
  }
}
