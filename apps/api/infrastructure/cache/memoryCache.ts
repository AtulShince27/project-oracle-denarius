import { CACHE_MAX_ENTRIES } from '../../constants/cache'
import { LOG_EVENTS } from '../../constants/logEvents'
import { getLog } from '../../shared/logging/context'

interface Entry<T> {
  value: T
  expires: number
}

/**
 * In-process TTL cache with in-flight de-duplication: ten widgets asking for
 * the same quote cause one upstream call. Logs every lookup as hit, miss or
 * joined (waited on a call already in flight). Swap for Redis once there is
 * more than one API process.
 */
export class MemoryCache {
  private readonly store = new Map<string, Entry<unknown>>()
  private readonly inflight = new Map<string, Promise<unknown>>()

  constructor(
    private readonly maxEntries = CACHE_MAX_ENTRIES,
    private readonly now: () => number = Date.now,
  ) {}

  get<T>(key: string): T | undefined {
    const hit = this.store.get(key)
    if (!hit) return undefined
    if (hit.expires < this.now()) {
      this.store.delete(key)
      return undefined
    }
    return hit.value as T
  }

  set<T>(key: string, value: T, ttlMs: number): void {
    if (this.store.size >= this.maxEntries) {
      // Map keeps insertion order, so the first key is the oldest.
      const oldest = this.store.keys().next().value
      if (oldest !== undefined) this.store.delete(oldest)
    }
    this.store.set(key, { value, expires: this.now() + ttlMs })
  }

  async wrap<T>(key: string, ttlMs: number, load: () => Promise<T>): Promise<T> {
    const log = getLog()
    const cached = this.get<T>(key)
    if (cached !== undefined) {
      log.debug({ event: LOG_EVENTS.cache.hit, key })
      return cached
    }
    const pending = this.inflight.get(key) as Promise<T> | undefined
    if (pending) {
      log.debug({ event: LOG_EVENTS.cache.joined, key })
      return pending
    }
    log.debug({ event: LOG_EVENTS.cache.miss, key })
    const p = load()
      .then((v) => {
        this.set(key, v, ttlMs)
        return v
      })
      .finally(() => this.inflight.delete(key))
    this.inflight.set(key, p)
    return p
  }

  get size(): number {
    return this.store.size
  }
}

export const cache = new MemoryCache()
