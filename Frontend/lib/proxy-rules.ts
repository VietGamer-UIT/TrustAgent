// Which requests the UI's API proxy forwards, kept apart from route.ts so scripts/check-proxy.mjs can test them.

// The log page loads only the browser's own records, by id. A list without ids would show every
// check on the shared tenant, so it is refused here (DESIGN.md 14.4).
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/
const MAX_IDS = 100

/** The query string to forward, or null when the route does not accept these parameters. */
export function forwardedQuery(subpath: string, params: URLSearchParams): string | null {
  if (subpath !== 'forensics/audit') return [...params.keys()].length ? null : ''
  if ([...params.keys()].some((k) => k !== 'ids' && k !== 'limit')) return null
  const ids = params.getAll('ids').flatMap((v) => v.split(','))
  if (!ids.length || ids.length > MAX_IDS || !ids.every((id) => UUID.test(id))) return null
  const out = new URLSearchParams({ ids: ids.join(',') })
  const limit = params.get('limit')
  if (limit !== null) {
    if (!/^\d{1,3}$/.test(limit)) return null
    out.set('limit', limit)
  }
  return `?${out}`
}

// Every visitor shares one API key, and the API allows 60 requests a minute per key. This keeps
// one visitor from using all of it: at most WRITE_LIMIT writes a minute from one address
// (UI_WRITES_PER_MINUTE, default 20; a check is two writes).
const WRITE_LIMIT = Number(process.env.UI_WRITES_PER_MINUTE) > 0 ? Number(process.env.UI_WRITES_PER_MINUTE) : 20
const WINDOW_MS = 60_000
const writes = new Map<string, number[]>()

export function clientAddress(headers: Headers): string {
  // The hosting proxy appends the address it saw, so the last entry is the one a client cannot forge.
  const forwarded = headers.get('x-forwarded-for')?.split(',').map((s) => s.trim()).filter(Boolean)
  return forwarded?.at(-1) || headers.get('x-real-ip') || 'local'
}

export function overLimit(address: string, now = Date.now(), limit = WRITE_LIMIT): boolean {
  if (writes.size > 10_000) {
    for (const [key, times] of writes) if (times[times.length - 1] < now - WINDOW_MS) writes.delete(key)
  }
  const recent = (writes.get(address) ?? []).filter((t) => t > now - WINDOW_MS)
  if (recent.length >= limit) {
    writes.set(address, recent)
    return true
  }
  recent.push(now)
  writes.set(address, recent)
  return false
}
