// One JSON line per event, the same shape as the API and quant logs: event, human msg, fields.
// Cloudflare's Workers Logs keep them. Nothing secret is ever passed in.

type Level = 'info' | 'warn' | 'error'
type Fields = { event: string; msg: string } & Record<string, unknown>

const WRITERS: Record<Level, (line: string) => void> = {
  info: (line) => console.log(line),
  warn: (line) => console.warn(line),
  error: (line) => console.error(line),
}

export function logLine(level: Level, fields: Fields): void {
  WRITERS[level](JSON.stringify({ level, source: 'nse-trigger', ...fields }))
}
