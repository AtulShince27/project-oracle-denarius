import { Router } from 'express'
import { z } from 'zod'
import { HISTORY_RANGES, DEFAULT_CHART_RANGE } from '@ft/constants'
import type { HistoryRange } from '@ft/types'
import { MAX_SEARCH_LENGTH } from '../../constants/providers'
import { validate } from '../../shared/middlewares/validate'
import { normaliseSymbol } from '../../shared/utils/symbols'
import { getHistory, getQuote, overview, search } from './market.service'

export const marketRouter = Router()

const SearchQuery = z.object({ q: z.string().trim().min(1).max(MAX_SEARCH_LENGTH) })
const HistoryQuery = z.object({
  range: z.enum(HISTORY_RANGES as [HistoryRange, ...HistoryRange[]]).default(DEFAULT_CHART_RANGE),
})

marketRouter.get('/search', validate(SearchQuery, 'query'), async (_req, res) => {
  res.json(await search(res.locals.query.q))
})

marketRouter.get('/overview', async (_req, res) => {
  res.json(await overview())
})

marketRouter.get('/quote/:symbol', async (req, res) => {
  res.json(await getQuote(normaliseSymbol(req.params.symbol)))
})

marketRouter.get('/history/:symbol', validate(HistoryQuery, 'query'), async (req, res) => {
  res.json(await getHistory(normaliseSymbol(req.params.symbol), res.locals.query.range as HistoryRange))
})
