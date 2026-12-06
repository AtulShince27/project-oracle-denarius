import { Router } from 'express'
import { normaliseSymbol } from '../../shared/utils/symbols'
import { getAnalysis } from './analysis.service'

export const analysisRouter = Router()

analysisRouter.get('/:symbol', async (req, res) => {
  res.json(await getAnalysis(normaliseSymbol(req.params.symbol)))
})
