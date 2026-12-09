'use client'

import type { Evidence } from '@/lib/api'
import { cn } from '@/lib/utils'

export interface EvidenceOwner {
  key: string
  label: string
  evidence: Evidence[]
}

interface Props {
  text: string
  owners: EvidenceOwner[]
  active: ReadonlySet<string>
  onActivate: (keys: ReadonlySet<string> | null) => void
}

/** The redacted description, with every fact's evidence highlighted. Pointing at (or focusing) a highlight marks
 *  the facts read from it; a fact pointed at in the table marks its words here. Plain text nodes only. */
export function DocumentView({ text, owners, active, onActivate }: Props) {
  const cuts = new Set([0, text.length])
  for (const o of owners) for (const e of o.evidence) cuts.add(e.start).add(e.end)
  const points = [...cuts].filter((p) => p >= 0 && p <= text.length).sort((a, b) => a - b)

  const pieces = []
  for (let i = 0; i + 1 < points.length; i++) {
    const [a, b] = [points[i], points[i + 1]]
    const covering = owners.filter((o) => o.evidence.some((e) => e.start <= a && e.end >= b))
    const words = text.slice(a, b)
    if (!covering.length) {
      pieces.push(<span key={a}>{words}</span>)
      continue
    }
    const keys = new Set(covering.map((o) => o.key))
    const isActive = covering.some((o) => active.has(o.key))
    pieces.push(
      <mark
        key={a}
        tabIndex={0}
        className={cn('evidence cursor-default', isActive && 'is-active')}
        title={`Căn cứ cho: ${covering.map((o) => o.label).join('; ')}`}
        onMouseEnter={() => onActivate(keys)}
        onMouseLeave={() => onActivate(null)}
        onFocus={() => onActivate(keys)}
        onBlur={() => onActivate(null)}
      >
        {words}
      </mark>,
    )
  }
  return <p className="whitespace-pre-wrap font-serif text-base leading-8 text-ink">{pieces}</p>
}
