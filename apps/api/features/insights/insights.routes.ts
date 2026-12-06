import { Router } from 'express'
import { INSIGHT_RATE_LIMIT } from '../../constants/http'
import { limiter } from '../../shared/middlewares/rateLimit'
import { normaliseSymbol } from '../../shared/utils/symbols'
import { getInsight, insightsEnabled } from './insights.service'

export const insightsRouter = Router()

insightsRouter.get('/status', (_req, res) => {
  res.json({ enabled: insightsEnabled() })
})

// LLM calls cost money: cap them so a family dashboard can't run up a bill by accident.
insightsRouter.post('/:symbol', limiter(INSIGHT_RATE_LIMIT), async (req, res) => {
  res.json(await getInsight(normaliseSymbol(req.params.symbol)))
})
