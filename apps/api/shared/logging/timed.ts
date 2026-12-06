import { performance } from 'node:perf_hooks'
import { OUTCOME, type TimedEvent } from '../../constants/logEvents'
import { isAppError } from '../errors'
import { getLog } from './context'

export type LogFields = Record<string, string | number | boolean | undefined>

const elapsed = (start: number) => Math.round(performance.now() - start)

/**
 * Wraps one step (a provider call, a file read, a computation) in breakpoint
 * logs: `<event>.started` at debug, then `.succeeded` or `.failed` with
 * `durationMs`. Failures log their code here; the full error is logged once,
 * by the error handler.
 */
export async function timed<T>(event: TimedEvent, fields: LogFields, fn: () => Promise<T>): Promise<T> {
  const log = getLog()
  const start = performance.now()
  log.debug({ event: event.started, ...fields })
  try {
    const result = await fn()
    log.debug({ event: event.succeeded, ...fields, outcome: OUTCOME.ok, durationMs: elapsed(start) })
    return result
  } catch (err) {
    log.warn({
      event: event.failed,
      ...fields,
      outcome: OUTCOME.error,
      durationMs: elapsed(start),
      code: isAppError(err) ? err.code : 'INTERNAL',
      reason: err instanceof Error ? err.message : String(err),
    })
    throw err
  }
}
