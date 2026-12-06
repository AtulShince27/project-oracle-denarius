// Layer 5 of the target architecture: a hosted LLM explains signals that were
// computed deterministically. It is told never to add facts that are not in
// the injected context.
import Anthropic from '@anthropic-ai/sdk'
import type { InsightResponse } from '@ft/types'
import { env } from '../../config/env'
import { CACHE_TTL_MS, cacheKey } from '../../constants/cache'
import { LOG_EVENTS } from '../../constants/logEvents'
import { NEWS_SHOWN_TO_AI, PROVIDER_NAME, SOURCE } from '../../constants/providers'
import { cache } from '../../infrastructure/cache/memoryCache'
import { AppError, isAppError } from '../../shared/errors'
import { timed } from '../../shared/logging/timed'
import { getAnalysis } from '../analysis/analysis.service'
import { getQuote } from '../market/market.service'
import { getNews } from '../news/news.service'
import { INSIGHT_MAX_TOKENS, INSIGHT_SYSTEM_PROMPT, INSIGHTS_DISABLED_DETAIL, userPrompt } from './prompt'

const client = env.ANTHROPIC_API_KEY ? new Anthropic({ apiKey: env.ANTHROPIC_API_KEY }) : null

export const insightsEnabled = () => client !== null

async function buildContext(symbol: string) {
  const [quote, analysis, news] = await Promise.all([
    getQuote(symbol),
    getAnalysis(symbol),
    getNews(symbol).catch(() => []),
  ])
  const headlines = news
    .slice(0, NEWS_SHOWN_TO_AI)
    .map((n) => ({ title: n.title, publisher: n.publisher, publishedAt: n.publishedAt }))
  return { quote, context: { quote, analysis, headlines } }
}

async function writeBrief(anthropic: Anthropic, symbol: string): Promise<InsightResponse> {
  const { quote, context } = await buildContext(symbol)
  try {
    const msg = await anthropic.messages.create({
      model: env.ANTHROPIC_MODEL,
      max_tokens: INSIGHT_MAX_TOKENS,
      system: INSIGHT_SYSTEM_PROMPT,
      messages: [{ role: 'user', content: userPrompt(quote.name, symbol, context) }],
    })
    const text = msg.content
      .filter((b): b is Anthropic.TextBlock => b.type === 'text')
      .map((b) => b.text)
      .join('\n')
      .trim()
    return { symbol, model: msg.model, generatedAt: new Date().toISOString(), text }
  } catch (err) {
    if (isAppError(err)) throw err
    throw new AppError('UPSTREAM_BAD_RESPONSE', `${PROVIDER_NAME.anthropic}: ${(err as Error).message}`, { cause: err })
  }
}

export async function getInsight(symbol: string): Promise<InsightResponse> {
  if (!client) throw new AppError('FEATURE_DISABLED', INSIGHTS_DISABLED_DETAIL)
  return cache.wrap(cacheKey('insight', symbol), CACHE_TTL_MS.insight, () =>
    timed(LOG_EVENTS.insight, { source: SOURCE.anthropic, symbol, model: env.ANTHROPIC_MODEL }, () =>
      writeBrief(client, symbol),
    ),
  )
}
