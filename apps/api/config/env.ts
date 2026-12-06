import { z } from 'zod'
import { DEFAULT_PORT } from '../constants/http'

const EnvSchema = z.object({
  NODE_ENV: z.enum(['development', 'test', 'production']).default('development'),
  PORT: z.coerce.number().int().positive().default(DEFAULT_PORT),
  LOG_LEVEL: z.enum(['trace', 'debug', 'info', 'warn', 'error', 'fatal', 'silent']).default('debug'),
  /** Write rotating JSON log files (one per day, 14 kept) for later analysis. */
  LOG_TO_FILE: z
    .enum(['true', 'false'])
    .default('true')
    .transform((v) => v === 'true'),
  LOG_DIR: z.string().default('./logs'),
  /** Base URL of the Python quant service (services/quant). */
  QUANT_URL: z.url().default('http://localhost:8001'),
  /** Comma-separated list of allowed browser origins. */
  CORS_ORIGIN: z.string().default('http://localhost:5173'),
  /** Where the MVP's JSON stores (watchlist) live. Swap for PostgreSQL later. */
  DATA_DIR: z.string().default('./data'),
  /** Optional — AI briefs are disabled without it; everything else works. */
  ANTHROPIC_API_KEY: z.string().min(1).optional(),
  ANTHROPIC_MODEL: z.string().default('claude-sonnet-5-5'),
  /** `demo` serves deterministic synthetic data — for offline development only. */
  MARKET_DATA: z.enum(['live', 'demo']).default('live'),
})

export type Env = z.infer<typeof EnvSchema>

const parsed = EnvSchema.safeParse(process.env)
if (!parsed.success) {
  // Process-scoped and pre-logger: fail loudly with the exact bad keys.
  console.error('Invalid environment configuration:', z.treeifyError(parsed.error))
  process.exit(1)
}

export const env: Env = parsed.data
