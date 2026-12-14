'use client'
import { useEffect, type RefObject } from 'react'

/** "/" moves focus to a page's search box, unless the person is typing somewhere. */
export function useSlashFocus(ref: RefObject<HTMLInputElement>) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return
      const el = document.activeElement as HTMLElement | null
      if (el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable)) return
      e.preventDefault()
      ref.current?.focus()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [ref])
}

/** Reads and writes this page's filters in the address, without adding history entries. */
export function setQuery(params: Record<string, string>) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v) q.set(k, v)
  const s = q.toString()
  history.replaceState(history.state, '', `${location.pathname}${s ? `?${s}` : ''}`)
}
