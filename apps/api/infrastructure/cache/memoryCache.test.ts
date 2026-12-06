import { beforeEach, describe, expect, it, vi } from 'vitest'
import { clearLogEvents, eventNames } from '../../shared/logging/memorySink'
import { MemoryCache } from './memoryCache'

beforeEach(() => clearLogEvents())

describe('MemoryCache', () => {
  it('loads once, then serves hits until the TTL passes', async () => {
    let t = 0
    const c = new MemoryCache(10, () => t)
    const load = vi.fn(async () => 'v')
    await c.wrap('k', 100, load)
    await c.wrap('k', 100, load)
    expect(load).toHaveBeenCalledTimes(1)
    t = 101
    await c.wrap('k', 100, load)
    expect(load).toHaveBeenCalledTimes(2)
    expect(eventNames()).toEqual(['cache.lookup.miss', 'cache.lookup.hit', 'cache.lookup.miss'])
  })

  it('joins a call already in flight', async () => {
    const c = new MemoryCache()
    let resolve!: (v: string) => void
    const load = vi.fn(() => new Promise<string>((r) => (resolve = r)))
    const a = c.wrap('k', 100, load)
    const b = c.wrap('k', 100, load)
    resolve('v')
    expect(await Promise.all([a, b])).toEqual(['v', 'v'])
    expect(load).toHaveBeenCalledTimes(1)
    expect(eventNames()).toContain('cache.lookup.joined')
  })

  it('does not cache failures', async () => {
    const c = new MemoryCache()
    await expect(c.wrap('k', 100, () => Promise.reject(new Error('x')))).rejects.toThrow()
    await expect(c.wrap('k', 100, async () => 'ok')).resolves.toBe('ok')
  })

  it('evicts the oldest entry when full', () => {
    const c = new MemoryCache(2)
    c.set('a', 1, 1000)
    c.set('b', 2, 1000)
    c.set('c', 3, 1000)
    expect(c.get('a')).toBeUndefined()
    expect(c.size).toBe(2)
  })
})
