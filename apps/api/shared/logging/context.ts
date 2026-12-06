import { AsyncLocalStorage } from 'node:async_hooks'
import type { RequestHandler } from 'express'
import { logger, type Logger } from '../../config/logger'

interface LogContext {
  log: Logger
  requestId?: string
}

const storage = new AsyncLocalStorage<LogContext>()

/** Runs `fn` with `log` as the logger `getLog()` returns, across awaits. */
export function runWithLog<T>(log: Logger, requestId: string | undefined, fn: () => T): T {
  return storage.run({ log, requestId }, fn)
}

/** Makes the request's logger (with its request id) available to services. */
export const requestContext: RequestHandler = (req, _res, next) => {
  runWithLog(req.log, String(req.id), next)
}

/** The current request's logger, or the process logger outside a request. */
export const getLog = (): Logger => storage.getStore()?.log ?? logger

export const getRequestId = (): string | undefined => storage.getStore()?.requestId
