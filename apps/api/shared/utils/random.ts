/* eslint-disable @typescript-eslint/no-magic-numbers -- published mulberry32 and hash constants */
const UINT32_RANGE = 4294967296

/** Deterministic pseudo-random numbers in [0, 1) (mulberry32). Same seed, same sequence. */
export function seededRandom(seed: number): () => number {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / UINT32_RANGE
  }
}

/** Stable 32-bit hash of a string, for seeding per-symbol series. */
export const hashString = (s: string): number => [...s].reduce((h, c) => (Math.imul(h, 31) + c.charCodeAt(0)) >>> 0, 7)
