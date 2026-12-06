import { rateLimit } from 'express-rate-limit'
import { AppError } from '../errors'

interface LimitOptions {
  windowMs: number
  limit: number
}

/** A rate limiter whose rejections are RATE_LIMITED problems like every other error. */
export const limiter = ({ windowMs, limit }: LimitOptions) =>
  rateLimit({
    windowMs,
    limit,
    standardHeaders: 'draft-8',
    legacyHeaders: false,
    handler: (_req, _res, next) => next(new AppError('RATE_LIMITED')),
  })
