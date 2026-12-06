import { AppError } from '../../shared/errors'
import { HTTP_TIMEOUT_MS, USER_AGENT } from '../../constants/http'

const NOT_FOUND = 404

/**
 * GET a JSON document. Maps every failure to a catalogue code:
 * timeout → UPSTREAM_TIMEOUT, network → UPSTREAM_UNAVAILABLE,
 * 404 → SYMBOL_NOT_FOUND, other non-2xx or bad JSON → UPSTREAM_BAD_RESPONSE.
 * `extraHeaders` is for our own services (e.g. the request id); never send it to third parties.
 */
export async function fetchJson<T>(
  provider: string,
  url: string,
  timeoutMs = HTTP_TIMEOUT_MS,
  extraHeaders: Record<string, string> = {},
): Promise<T> {
  let res: Response
  try {
    res = await fetch(url, {
      signal: AbortSignal.timeout(timeoutMs),
      headers: { accept: 'application/json', 'user-agent': USER_AGENT, ...extraHeaders },
    })
  } catch (err) {
    if ((err as Error)?.name === 'TimeoutError') {
      throw new AppError('UPSTREAM_TIMEOUT', `${provider} did not answer within ${timeoutMs} ms`, { cause: err })
    }
    throw new AppError('UPSTREAM_UNAVAILABLE', `${provider} could not be reached`, { cause: err })
  }
  if (res.status === NOT_FOUND) throw new AppError('SYMBOL_NOT_FOUND', `${provider} has no such item`)
  if (!res.ok) throw new AppError('UPSTREAM_BAD_RESPONSE', `${provider} answered HTTP ${res.status}`)
  try {
    return (await res.json()) as T
  } catch (err) {
    throw new AppError('UPSTREAM_BAD_RESPONSE', `${provider} sent a body that is not JSON`, { cause: err })
  }
}
