import type { NextFunction, Request, Response } from 'express'
import { z, type ZodType } from 'zod'
import { LOG_EVENTS } from '../../constants/logEvents'
import { AppError } from '../errors'

type Part = 'body' | 'query' | 'params'

/**
 * Validates `req[part]` against a Zod schema. Parsed values go to
 * `res.locals[part]` (Express 5 makes `req.query` read-only). Failures become
 * VALIDATION_FAILED problems listing each bad field.
 */
export const validate =
  (schema: ZodType, part: Part = 'body') =>
  (req: Request, res: Response, next: NextFunction) => {
    const result = schema.safeParse(req[part])
    if (!result.success) {
      const errors = z.flattenError(result.error)
      req.log.warn({ event: LOG_EVENTS.validation.failed, part, fields: Object.keys(errors.fieldErrors) })
      return next(new AppError('VALIDATION_FAILED', `Invalid request ${part}`, { errors }))
    }
    req.log.debug({ event: LOG_EVENTS.validation.passed, part })
    res.locals[part] = result.data
    if (part === 'body') req.body = result.data
    next()
  }
