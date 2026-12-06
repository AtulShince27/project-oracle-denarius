import { Router } from 'express'
import { normaliseSymbol } from '../../shared/utils/symbols'
import { getNews } from './news.service'

export const newsRouter = Router()

newsRouter.get('/:symbol', async (req, res) => {
  res.json(await getNews(normaliseSymbol(req.params.symbol)))
})
