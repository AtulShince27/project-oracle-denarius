/**
 * In-memory log destination used when NODE_ENV=test, so tests can assert on
 * the exact events a code path emits.
 */
type LogLine = Record<string, unknown>

const lines: LogLine[] = []

export const memorySink = {
  write(chunk: string): void {
    for (const raw of chunk.split('\n')) {
      if (raw.trim()) lines.push(JSON.parse(raw) as LogLine)
    }
  },
}

export const readLogEvents = (): LogLine[] => [...lines]

export const clearLogEvents = (): void => {
  lines.length = 0
}

export const eventNames = (): string[] => lines.map((l) => String(l.event ?? ''))
