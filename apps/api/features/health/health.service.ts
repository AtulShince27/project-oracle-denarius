import { env } from '../../config/env'
import { QUANT_HEALTH_TIMEOUT_MS } from '../../constants/http'
import { LOG_EVENTS, REQUEST_ID_HEADER } from '../../constants/logEvents'
import { SOURCE } from '../../constants/providers'
import { fetchJson } from '../../infrastructure/http/fetchJson'
import { getRequestId } from '../../shared/logging/context'
import { timed } from '../../shared/logging/timed'

export const SERVICE_STATUS = { up: 'up', down: 'down' } as const
type ServiceStatus = (typeof SERVICE_STATUS)[keyof typeof SERVICE_STATUS]

const QUANT_HEALTH_PATH = '/health'

/** Whether the Python quant service answers. A down service never fails the API's own health. */
export async function quantStatus(): Promise<{ status: ServiceStatus; url: string }> {
  const url = env.QUANT_URL
  const reqId = getRequestId()
  // Forward our request id so the quant service's log lines join this request's.
  const headers: Record<string, string> = reqId ? { [REQUEST_ID_HEADER]: reqId } : {}
  try {
    await timed(LOG_EVENTS.quant, { source: SOURCE.quant, url }, () =>
      fetchJson(SOURCE.quant, `${url}${QUANT_HEALTH_PATH}`, QUANT_HEALTH_TIMEOUT_MS, headers),
    )
    return { status: SERVICE_STATUS.up, url }
  } catch {
    return { status: SERVICE_STATUS.down, url }
  }
}

export async function health() {
  return {
    status: 'ok',
    marketData: env.MARKET_DATA,
    quant: await quantStatus(),
    time: new Date().toISOString(),
  }
}
