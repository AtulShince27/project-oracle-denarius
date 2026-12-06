import { Router } from 'express'
import { z } from 'zod'
import { HTTP_STATUS } from '../../constants/http'
import { validate } from '../../shared/middlewares/validate'
import { normaliseSymbol } from '../../shared/utils/symbols'
import { WATCHLIST_LIMITS } from './constants'
import { watchlistRows } from './watchlist.service'
import { addItem, listItems, removeItem } from './watchlist.store'

export const watchlistRouter = Router()

const AddBody = z.object({
  symbol: z.string().trim().min(1).max(WATCHLIST_LIMITS.symbolLength),
  name: z.string().trim().min(1).max(WATCHLIST_LIMITS.nameLength),
  note: z.string().trim().max(WATCHLIST_LIMITS.noteLength).optional(),
})

watchlistRouter.get('/', async (_req, res) => {
  res.json(await listItems())
})

/** Watchlist enriched with live quote, signal and sparkline. */
watchlistRouter.get('/rows', async (_req, res) => {
  res.json(await watchlistRows())
})

watchlistRouter.post('/', validate(AddBody), async (req, res) => {
  const body = req.body as z.infer<typeof AddBody>
  res.status(HTTP_STATUS.created).json(await addItem({ ...body, symbol: normaliseSymbol(body.symbol) }))
})

watchlistRouter.delete('/:symbol', async (req, res) => {
  res.json(await removeItem(normaliseSymbol(req.params.symbol)))
})
