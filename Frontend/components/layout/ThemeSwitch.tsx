'use client'
import { useEffect, useState, type KeyboardEvent } from 'react'

import { Icon } from '@/components/brand/Mascot'
import { store } from '@/lib/history'

type Theme = 'system' | 'light' | 'dark'
const ORDER: [Theme, string, string][] = [
  ['system', 'Theo hệ thống', 'auto'],
  ['light', 'Sáng', 'sun'],
  ['dark', 'Tối', 'moon'],
]

function apply(t: Theme) {
  const dark = t === 'dark' || (t === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
}

/** The script that sets the theme before the first paint, so a dark page never flashes light. */
export const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem('ta-theme')||'system';var d=t==='dark'||(t==='system'&&matchMedia('(prefers-color-scheme: dark)').matches);document.documentElement.dataset.theme=d?'dark':'light'}catch(e){}})()`

export function ThemeSwitch() {
  // null until the saved choice is read: applying 'system' first would flash the other theme over the one
  // THEME_SCRIPT already set.
  const [theme, setTheme] = useState<Theme | null>(null)
  useEffect(() => {
    const saved = store.get('ta-theme')
    setTheme(saved === 'light' || saved === 'dark' ? saved : 'system')
  }, [])
  useEffect(() => {
    if (!theme) return
    apply(theme)
    if (theme !== 'system') return
    const mq = matchMedia('(prefers-color-scheme: dark)')
    const on = () => apply('system')
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [theme])
  const choose = (t: Theme) => {
    setTheme(t)
    store.set('ta-theme', t)
  }
  const keys = (e: KeyboardEvent) => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
    e.preventDefault()
    const i = ORDER.findIndex(([t]) => t === (theme ?? 'system'))
    const next = ORDER[(i + (e.key === 'ArrowRight' ? 1 : 2)) % 3][0]
    choose(next)
    ;(e.currentTarget.querySelector(`[data-t="${next}"]`) as HTMLElement | null)?.focus()
  }
  return (
    <div className="theme" role="radiogroup" aria-label="Giao diện" onKeyDown={keys}>
      {ORDER.map(([t, label, icon]) => (
        <button
          key={t}
          type="button"
          role="radio"
          data-t={t}
          title={label}
          aria-label={label}
          aria-checked={theme === t}
          tabIndex={(theme ?? 'system') === t ? 0 : -1}
          onClick={() => choose(t)}
        >
          <Icon name={icon} />
        </button>
      ))}
    </div>
  )
}
