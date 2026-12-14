// This browser's own checks: the audit ids it made, newest first (DESIGN.md 14.4). Ids are random UUIDs.
const KEY = 'ta-history'
const MAX = 200
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

export function readHistory(): string[] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '[]')
    return Array.isArray(raw) ? raw.filter((x): x is string => typeof x === 'string' && UUID.test(x)).slice(0, MAX) : []
  } catch {
    return []
  }
}

export function remember(id: string): void {
  if (!UUID.test(id)) return
  try {
    localStorage.setItem(KEY, JSON.stringify([id, ...readHistory().filter((x) => x !== id)].slice(0, MAX)))
  } catch {
    // Private mode or full storage: the check still worked, it just is not listed here later.
  }
}

/** Small key-value storage that never throws (theme, draft). */
export const store = {
  get(key: string): string | null {
    try {
      return localStorage.getItem(key)
    } catch {
      return null
    }
  },
  set(key: string, value: string): void {
    try {
      localStorage.setItem(key, value)
    } catch {
      // ignored, see remember()
    }
  },
}
