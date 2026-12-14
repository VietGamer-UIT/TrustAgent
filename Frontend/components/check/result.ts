// The result of one check as plain data, shared by the result screen, its files and Hỏi TrustAgent.
import type { AuditStatus, CheckOutcome, FactValue, MissingFact, Verdict, Violation } from '@/lib/api'
import { OUTCOME, STATUS_LABELS, formatValue } from '@/lib/labels'
import type { Block } from '@/lib/export/pdf'
import { stamp } from '@/lib/export/save'

export interface ConfirmedFact {
  key: string
  label: string
  value: FactValue
  machine: FactValue
  changed: boolean
}

export interface CheckResult {
  verdict: Verdict
  areas: string[]
  facts: ConfirmedFact[]
  text: string
  at: Date
}

/** Open questions, once each. */
export function questions(missing: MissingFact[]): string[] {
  return [...new Set(missing.map((m) => m.question))]
}

/** The line under the status word (DESIGN.md 12.1). */
export function countLine(v: Verdict): string {
  const counted = v.checks.filter((c) => c.outcome !== 'not_applicable')
  if (v.status === 'violation') {
    const n = new Set(v.violations.map((x) => x.rule)).size
    return `${n} trong ${Math.max(n, v.checks.length)} quy định bị vi phạm`
  }
  if (v.status === 'needs_review') return `Trả lời ${questions(v.missing_facts).length} câu hỏi để có kết luận`
  if (v.status === 'compliant') {
    const ok = counted.filter((c) => c.outcome === 'satisfied').length
    return ok ? `Đáp ứng ${ok} quy định đã đối chiếu` : 'Không quy định nào đã đối chiếu áp dụng cho mô tả này'
  }
  return 'Mô tả không thuộc lĩnh vực nào TrustAgent kiểm tra.'
}

/** One violation per rule, with every detail the server gave for it. */
export function byRule(violations: Violation[]): (Violation & { details: string[] })[] {
  const out = new Map<string, Violation & { details: string[] }>()
  for (const v of violations) {
    const seen = out.get(v.rule)
    if (seen) {
      if (!seen.details.includes(v.detail)) seen.details.push(v.detail)
    } else out.set(v.rule, { ...v, details: [v.detail] })
  }
  return [...out.values()]
}

const changedLine = (f: ConfirmedFact) => `${f.label}: ${formatValue(f.machine, f.label)} thành ${formatValue(f.value, f.label)}`
const checkLine = (c: CheckOutcome) => `${c.title}: ${OUTCOME[c.outcome].label}`

export function resultLines(r: CheckResult): string[] {
  const { verdict: v } = r
  const L = ['Kết quả kiểm tra TrustAgent', `${stamp(r.at).text}, lĩnh vực ${r.areas.join(', ') || 'không có'}`, '']
  L.push(`Kết luận: ${STATUS_LABELS[v.status as AuditStatus]}`, countLine(v), '')
  const vs = byRule(v.violations)
  if (vs.length) {
    L.push('Chỗ vi phạm')
    vs.forEach((x, i) => L.push(`${i + 1}. ${x.title}`, ...x.details.map((d) => `   ${d}`), `   ${x.legal_reference}: “${x.quote}”`))
    L.push('')
  }
  const qs = questions(v.missing_facts)
  if (qs.length) L.push('Cần trả lời thêm', ...qs.map((q) => `- ${q}`), '')
  const changed = r.facts.filter((f) => f.changed)
  if (changed.length) L.push('Dữ kiện bạn đã sửa', ...changed.map((f) => `- ${changedLine(f)}`), '')
  if (v.checks.length) L.push('Các quy định đã đối chiếu', ...v.checks.map((c) => `- ${checkLine(c)}`), '')
  if (r.facts.length) L.push('Dữ kiện kết quả dựa vào', ...r.facts.map((f) => `- ${f.label}: ${formatValue(f.value, f.label)}`), '')
  L.push('Mô tả đã che thông tin cá nhân', r.text, '', 'Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý.')
  return L
}

const TONE = { violation: 'seal', compliant: 'pass', needs_review: 'warn', needs_confirmation: 'warn', out_of_scope: 'idle' } as const
const OUT_TONE = { violated: 'seal', satisfied: 'pass', undetermined: 'warn', not_applicable: 'idle' } as const

export function resultBlocks(r: CheckResult): Block[] {
  const { verdict: v } = r
  const b: Block[] = [
    { t: STATUS_LABELS[v.status as AuditStatus], w: 700, s: 52, lh: 1.15, c: TONE[v.status], gap: 10 },
    { t: countLine(v), s: 24, c: 'soft', gap: 4 },
    { t: `${stamp(r.at).text}, lĩnh vực ${r.areas.join(', ') || 'không có'}`, s: 22, c: 'dim', gap: 8 },
    { rule: true },
  ]
  const vs = byRule(v.violations)
  if (vs.length) {
    b.push({ t: 'Chỗ vi phạm', w: 700, s: 28, gap: 6 })
    for (const x of vs)
      b.push(
        { t: x.title, w: 600, s: 24, gap: 16 },
        ...x.details.map((d): Block => ({ t: d, s: 23, bar: 'seal', gap: 6 })),
        { t: x.legal_reference, s: 20, c: 'dim', gap: 8 },
        { t: `“${x.quote}”`, s: 22, f: 'doc', c: 'soft', gap: 4 },
      )
  }
  const qs = questions(v.missing_facts)
  if (qs.length) {
    b.push({ t: 'Cần trả lời thêm', w: 700, s: 28, gap: 30 })
    qs.forEach((q) => b.push({ t: q, s: 23, bar: 'warn', gap: 10 }))
  }
  const changed = r.facts.filter((f) => f.changed)
  if (changed.length) {
    b.push({ t: 'Dữ kiện bạn đã sửa', w: 700, s: 28, gap: 30 })
    changed.forEach((f) => b.push({ t: changedLine(f), s: 22, gap: 6 }))
  }
  if (v.checks.length) {
    b.push({ t: 'Các quy định đã đối chiếu', w: 700, s: 28, gap: 30 })
    v.checks.forEach((c) => b.push({ t: `${OUTCOME[c.outcome].label}: ${c.title}`, s: 22, c: OUT_TONE[c.outcome], gap: 6 }))
  }
  if (r.facts.length) {
    b.push({ t: 'Dữ kiện kết quả dựa vào', w: 700, s: 28, gap: 30 })
    r.facts.forEach((f) => b.push({ t: `${f.label}: ${formatValue(f.value, f.label)}`, s: 22, gap: 4 }))
  }
  b.push({ t: 'Mô tả đã che thông tin cá nhân', w: 700, s: 28, gap: 30 }, { t: r.text, s: 22, f: 'doc', c: 'soft', gap: 6 })
  return b
}
