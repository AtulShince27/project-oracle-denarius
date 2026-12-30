// Cloudflare Worker: at each cron in wrangler.json, start the matching run of the NSE clean update
// on GitHub (owner's decision, 2026-12-30: GitHub's own schedule ran hours late). GitHub's
// schedule stays as a backup; a second run on the same day exits as "nothing new".
import { CRON_RUNS, LOG_EVENTS } from './constants'
import { type Deps, dispatchWorkflow } from './dispatch'
import { TriggerError } from './errors'
import { logLine } from './log'

export type Env = {
  GITHUB_DISPATCH_TOKEN: string // secret: wrangler secret put GITHUB_DISPATCH_TOKEN
  GITHUB_REPOSITORY: string
  WORKFLOW_FILE: string
  WORKFLOW_REF: string
}

const realDeps: Deps = {
  fetchFn: (url, init) => fetch(url, init),
  sleep: (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
}

export async function handleScheduled(cron: string, env: Env, deps: Deps = realDeps): Promise<void> {
  const run = CRON_RUNS[cron]
  try {
    if (!run) throw new TriggerError('TRIGGER_UNKNOWN_CRON')
    if (!env.GITHUB_DISPATCH_TOKEN) throw new TriggerError('TRIGGER_MISSING_TOKEN')
    const request = {
      token: env.GITHUB_DISPATCH_TOKEN,
      repository: env.GITHUB_REPOSITORY,
      workflow: env.WORKFLOW_FILE,
      ref: env.WORKFLOW_REF,
      run,
    }
    const { attempts, status } = await dispatchWorkflow(request, deps)
    logLine('info', {
      event: LOG_EVENTS.DISPATCH_SUCCEEDED,
      msg: `Started the ${run} run of ${env.WORKFLOW_FILE} on ${env.WORKFLOW_REF}`,
      run,
      cron,
      status,
      attempts,
    })
  } catch (err) {
    const known = err instanceof TriggerError ? err : new TriggerError('GITHUB_UNAVAILABLE', { cause: err })
    logLine('error', {
      event: LOG_EVENTS.DISPATCH_FAILED,
      msg: `Could not start the ${run ?? 'unknown'} run: ${known.message}`,
      run,
      cron,
      code: known.code,
      status: known.status,
    })
    throw known // marks the invocation failed in Cloudflare's dashboard
  }
}

export default {
  scheduled(controller: ScheduledController, env: Env, ctx: ExecutionContext): void {
    ctx.waitUntil(handleScheduled(controller.cron, env))
  },
} satisfies ExportedHandler<Env>
