// Every value the trigger uses, in one place (docs/ENGINEERING_STANDARDS.md rule 6).

/** Cloudflare cron (UTC) → the run of nse-update.yml it starts. IST = UTC + 5:30. Keep in step with wrangler.json. */
export const CRON_RUNS: Readonly<Record<string, RunName>> = {
  '30 14 * * 1-5': 'evening', // 20:00 IST weekdays: --if-published, a file not posted yet only warns
  '30 17 * * 1-5': 'late', // 23:00 IST weekdays: a missing file fails the run
  '40 3 1 * *': 'holidays', // 09:10 IST on the 1st: lake nse-holidays
}

export type RunName = 'evening' | 'late' | 'holidays'

// GitHub REST API: "Create a workflow dispatch event" (docs.github.com/en/rest/actions/workflows, as of 2026-12-30).
export const GITHUB_API = 'https://api.github.com'
export const GITHUB_API_VERSION = '2022-11-28'
export const GITHUB_ACCEPT = 'application/vnd.github+json'
export const USER_AGENT = 'oracle-denarius-nse-trigger'
export const dispatchUrl = (repository: string, workflow: string): string =>
  `${GITHUB_API}/repos/${repository}/actions/workflows/${workflow}/dispatches`

export const HTTP = {
  OK: 200,
  NO_CONTENT: 204,
  UNAUTHORIZED: 401,
  FORBIDDEN: 403,
  NOT_FOUND: 404,
  TOO_MANY: 429,
} as const
export const HTTP_SERVER_ERROR_MIN = 500

// Three attempts, waiting 2 s then 4 s: covers a brief GitHub outage, well inside a cron invocation's time limit.
export const MAX_ATTEMPTS = 3
export const FIRST_RETRY_WAIT_MS = 2_000
export const RETRY_GROWTH = 2
export const MS_PER_SECOND = 1_000

export const LOG_EVENTS = {
  DISPATCH_SUCCEEDED: 'trigger.dispatch.succeeded',
  DISPATCH_RETRYING: 'trigger.dispatch.retrying',
  DISPATCH_FAILED: 'trigger.dispatch.failed',
} as const
