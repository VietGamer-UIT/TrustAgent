'use client'

import { useEffect, useState } from 'react'

import type { Evidence } from '@/lib/api'
import { Tokens } from '@/lib/highlight'

export interface EvidenceOwner {
  key: string
  label: string
  evidence: Evidence[]
}

interface Props {
  text: string
  owners: EvidenceOwner[]
  active: ReadonlySet<string>
  /** Highlights draw in one by one when the step opens (off when motion is reduced). */
  sweep: boolean
  onActivate: (keys: ReadonlySet<string> | null) => void
  onPick: (key: string) => void
}

/** The redacted description with each fact's evidence under a highlighter mark. Pointing at or focusing a mark
 *  marks its questions; clicking it goes to the first one. Plain text nodes only. */
export function DocumentView({ text, owners, active, sweep, onActivate, onPick }: Props) {
  // The server counts characters as code points; a JS string index counts UTF-16 units (an emoji is two).
  const chars = Array.from(text)
  const cuts = new Set([0, chars.length])
  for (const o of owners) for (const e of o.evidence) cuts.add(e.start).add(e.end)
  const points = [...cuts].filter((p) => p >= 0 && p <= chars.length).sort((a, b) => a - b)

  const marks: { a: number; words: string; keys: string[]; labels: string[] }[] = []
  const pieces: ({ kind: 'text'; a: number; words: string } | { kind: 'mark'; i: number })[] = []
  for (let i = 0; i + 1 < points.length; i++) {
    const [a, b] = [points[i], points[i + 1]]
    const covering = owners.filter((o) => o.evidence.some((e) => e.start <= a && e.end >= b))
    const words = chars.slice(a, b).join('')
    if (!covering.length) pieces.push({ kind: 'text', a, words })
    else {
      pieces.push({ kind: 'mark', i: marks.length })
      marks.push({ a, words, keys: covering.map((o) => o.key), labels: covering.map((o) => o.label) })
    }
  }

  const [lit, setLit] = useState(sweep ? 0 : Infinity)
  useEffect(() => {
    if (!sweep || matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setLit(Infinity)
      return
    }
    setLit(0)
    let n = 0
    const timer = setInterval(() => {
      n += 1
      setLit(n)
      if (n >= marks.length) clearInterval(timer)
    }, 200)
    return () => clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, sweep])

  return (
    <p className="txt">
      {pieces.map((p) => {
        if (p.kind === 'text') return <Tokens key={p.a} text={p.words} />
        const m = marks[p.i]
        const keys = new Set(m.keys)
        const hot = m.keys.some((k) => active.has(k))
        return (
          <mark
            key={m.a}
            tabIndex={0}
            className={`ev${p.i < lit ? ' lit' : ''}${hot ? ' hot' : ''}`}
            title={m.labels.join('; ')}
            onMouseEnter={() => onActivate(keys)}
            onMouseLeave={() => onActivate(null)}
            onFocus={() => onActivate(keys)}
            onBlur={() => onActivate(null)}
            onClick={() => onPick(m.keys[0])}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onPick(m.keys[0])
              }
            }}
          >
            <Tokens text={m.words} />
          </mark>
        )
      })}
    </p>
  )
}
