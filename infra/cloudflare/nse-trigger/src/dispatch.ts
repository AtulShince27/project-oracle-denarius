// Ask GitHub to start one run of a workflow, retrying only what a retry can fix.
import {
  dispatchUrl,
  FIRST_RETRY_WAIT_MS,
  GITHUB_ACCEPT,
  GITHUB_API_VERSION,
  HTTP,
  HTTP_SERVER_ERROR_MIN,
  LOG_EVENTS,
  MAX_ATTEMPTS,
  MS_PER_SECOND,
  RETRY_GROWTH,
  type RunName,
  USER_AGENT,
} from './constants'
import { type ErrorCode, TriggerError } from './errors'
import { logLine } from './log'

export type DispatchRequest = { token: string; repository: string; workflow: string; ref: string; run: RunName }
export type Deps = {
  fetchFn: (url: string, init: RequestInit) => Promise<Response>
  sleep: (ms: number) => Promise<void>
}
export type DispatchResult = { attempts: number; status: number }

const FINAL: Readonly<Record<number, ErrorCode>> = {
  [HTTP.UNAUTHORIZED]: 'GITHUB_AUTH_FAILED',
  [HTTP.FORBIDDEN]: 'GITHUB_AUTH_FAILED',
  [HTTP.NOT_FOUND]: 'GITHUB_NOT_FOUND',
}

const succeeded = (status: number): boolean => status === HTTP.NO_CONTENT || status === HTTP.OK
const retryable = (status: number): boolean => status === HTTP.TOO_MANY || status >= HTTP_SERVER_ERROR_MIN

export async function dispatchWorkflow(request: DispatchRequest, deps: Deps): Promise<DispatchResult> {
  let lastStatus: number | undefined
  let lastCause: unknown
  for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
    try {
      const response = await deps.fetchFn(dispatchUrl(request.repository, request.workflow), buildInit(request))
      lastStatus = response.status
      if (succeeded(response.status)) return { attempts: attempt, status: response.status }
      if (!retryable(response.status)) {
        throw new TriggerError(FINAL[response.status] ?? 'GITHUB_REJECTED', { status: response.status })
      }
    } catch (err) {
      if (err instanceof TriggerError) throw err
      lastStatus = undefined // a network failure: no answer this time, worth another attempt
      lastCause = err
    }
    if (attempt < MAX_ATTEMPTS) await waitBeforeRetry(request.run, attempt, lastStatus, deps)
  }
  throw new TriggerError('GITHUB_UNAVAILABLE', { status: lastStatus, cause: lastCause })
}

function buildInit(request: DispatchRequest): RequestInit {
  return {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${request.token}`,
      Accept: GITHUB_ACCEPT,
      'X-GitHub-Api-Version': GITHUB_API_VERSION,
      'User-Agent': USER_AGENT,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ ref: request.ref, inputs: { run: request.run } }),
  }
}

async function waitBeforeRetry(run: RunName, attempt: number, status: number | undefined, deps: Deps): Promise<void> {
  const waitMs = FIRST_RETRY_WAIT_MS * RETRY_GROWTH ** (attempt - 1)
  const answer = status === undefined ? 'no answer' : `status ${status}`
  logLine('warn', {
    event: LOG_EVENTS.DISPATCH_RETRYING,
    msg: `Starting the ${run} run: GitHub gave ${answer}; trying again in ${waitMs / MS_PER_SECOND} s`,
    run,
    attempt,
    status,
    waitMs,
  })
  await deps.sleep(waitMs)
}
