import { ERROR_CATALOGUE, type ErrorCode } from '../../constants/errors'

export interface AppErrorOptions {
  /** The underlying error, kept for logs and never sent to clients. */
  cause?: unknown
  /** Field-level issues for VALIDATION_FAILED. */
  errors?: unknown
}

/**
 * The only error type feature code throws. Its status and title come from the
 * error catalogue; `message` is the human-readable detail for this occurrence.
 */
export class AppError extends Error {
  readonly code: ErrorCode
  readonly status: number
  readonly title: string
  readonly errors?: unknown

  constructor(code: ErrorCode, detail?: string, options: AppErrorOptions = {}) {
    const entry = ERROR_CATALOGUE[code]
    super(detail ?? entry.title, { cause: options.cause })
    this.name = 'AppError'
    this.code = code
    this.status = entry.status
    this.title = entry.title
    this.errors = options.errors
  }
}

export const isAppError = (err: unknown): err is AppError => err instanceof AppError
