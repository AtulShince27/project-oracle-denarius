// MVP persistence: one JSON file. Writes are serialised and atomic (write a
// temp file, then rename). Replace with a PostgreSQL repository in Phase 6,
// keeping these function signatures.
import { mkdir, readFile, rename, writeFile } from 'node:fs/promises'
import path from 'node:path'
import type { WatchlistItem } from '@ft/types'
import { env } from '../../config/env'
import { LOG_EVENTS } from '../../constants/logEvents'
import { SOURCE } from '../../constants/providers'
import { timed } from '../../shared/logging/timed'
import { JSON_INDENT, WATCHLIST_FILE, WATCHLIST_SEED } from './constants'

const FILE = path.resolve(env.DATA_DIR, WATCHLIST_FILE)
const FILE_MISSING = 'ENOENT'

let queue: Promise<unknown> = Promise.resolve()
const serial = <T>(fn: () => Promise<T>): Promise<T> => {
  const next = queue.then(fn, fn)
  queue = next.catch(() => undefined)
  return next
}

function read(): Promise<WatchlistItem[]> {
  return timed(LOG_EVENTS.store.read, { source: SOURCE.watchlistFile }, async () => {
    try {
      return JSON.parse(await readFile(FILE, 'utf8')) as WatchlistItem[]
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code === FILE_MISSING) return WATCHLIST_SEED
      throw err
    }
  })
}

function write(items: WatchlistItem[]): Promise<void> {
  return timed(LOG_EVENTS.store.write, { source: SOURCE.watchlistFile, items: items.length }, async () => {
    await mkdir(path.dirname(FILE), { recursive: true })
    const tmp = `${FILE}.${process.pid}.tmp`
    await writeFile(tmp, JSON.stringify(items, null, JSON_INDENT))
    await rename(tmp, FILE)
  })
}

export const listItems = () => serial(read)

export const addItem = (item: Omit<WatchlistItem, 'addedAt'>) =>
  serial(async () => {
    const items = await read()
    const existing = items.find((i) => i.symbol === item.symbol)
    if (existing) {
      if (item.note !== undefined) existing.note = item.note
    } else {
      items.push({ ...item, addedAt: new Date().toISOString() })
    }
    await write(items)
    return items
  })

export const removeItem = (symbol: string) =>
  serial(async () => {
    const items = (await read()).filter((i) => i.symbol !== symbol)
    await write(items)
    return items
  })
