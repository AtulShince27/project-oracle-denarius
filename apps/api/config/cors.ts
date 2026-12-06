import type { CorsOptions } from 'cors'
import { AppError } from '../shared/errors'
import { env } from './env'

const allowed = new Set(
  env.CORS_ORIGIN.split(',')
    .map((o) => o.trim())
    .filter(Boolean),
)

export const corsOptions: CorsOptions = {
  origin: (origin, cb) => {
    // Same-origin and non-browser requests carry no Origin header.
    if (!origin || allowed.has(origin)) return cb(null, true)
    cb(new AppError('ORIGIN_NOT_ALLOWED', `Origin ${origin} is not in CORS_ORIGIN`))
  },
  methods: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'],
  exposedHeaders: ['x-request-id'],
}
