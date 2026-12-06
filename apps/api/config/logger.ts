import path from 'node:path'
import { pino, type LoggerOptions, type TransportTargetOptions } from 'pino'
import { LOG_REDACT_PATHS } from '../constants/logEvents'
import { memorySink } from '../shared/logging/memorySink'
import { env } from './env'

const LOG_FILE_RETENTION_DAYS = 14

const options: LoggerOptions = {
  level: env.LOG_LEVEL,
  base: { service: 'api' },
  redact: { paths: LOG_REDACT_PATHS, censor: '[redacted]' },
  timestamp: pino.stdTimeFunctions.isoTime,
}

function targets(): TransportTargetOptions[] {
  const out: TransportTargetOptions[] = [
    env.NODE_ENV === 'production'
      ? { target: 'pino/file', level: env.LOG_LEVEL, options: { destination: 1 } }
      : {
          target: 'pino-pretty',
          level: env.LOG_LEVEL,
          options: { colorize: true, translateTime: 'SYS:HH:MM:ss', ignore: 'pid,hostname,service' },
        },
  ]
  if (env.LOG_TO_FILE) {
    out.push({
      target: 'pino-roll',
      level: env.LOG_LEVEL,
      options: {
        file: path.resolve(env.LOG_DIR, 'api'),
        extension: '.log',
        frequency: 'daily',
        dateFormat: 'yyyy-MM-dd',
        mkdir: true,
        limit: { count: LOG_FILE_RETENTION_DAYS },
      },
    })
  }
  return out
}

/**
 * Process logger: startup, shutdown, background work. Inside a request use
 * `getLog()` from shared/logging/context, which returns the request's logger.
 * Pretty in the terminal during development; JSON lines in log files.
 */
export const logger =
  env.NODE_ENV === 'test' ? pino(options, memorySink) : pino({ ...options, transport: { targets: targets() } })

export type { Logger } from 'pino'
