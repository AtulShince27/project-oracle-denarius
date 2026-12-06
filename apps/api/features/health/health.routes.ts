import { Router } from 'express'
import { health } from './health.service'

export const healthRouter = Router()

healthRouter.get('/', async (_req, res) => {
  res.json(await health())
})
