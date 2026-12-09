'use client'

import type { AuditStatus, ChangedFact, FactRow, MissingFact, Violation } from '@/lib/api'
import { STATUS_LABELS, STATUS_MEANING, formatValue, scenarioLabel } from '@/lib/labels'
import { cn } from '@/lib/utils'

export const STATUS_TONE: Record<AuditStatus, { bar: string; text: string; wash: string }> = {
  violation: { bar: 'border-l-seal', text: 'text-seal', wash: 'bg-seal-wash' },
  compliant: { bar: 'border-l-pass', text: 'text-pass', wash: 'bg-pass-wash' },
  needs_review: { bar: 'border-l-caution', text: 'text-caution', wash: 'bg-caution-wash' },
  needs_confirmation: { bar: 'border-l-caution', text: 'text-caution', wash: 'bg-caution-wash' },
  out_of_scope: { bar: 'border-l-idle', text: 'text-idle', wash: 'bg-idle-wash' },
}

export function StatusBlock({ status, scenario }: { status: AuditStatus; scenario?: string }) {
  const tone = STATUS_TONE[status]
  return (
    <div className={cn('rounded-md border border-rule border-l-[6px] px-5 py-4', tone.bar, tone.wash)}>
      <p className="text-xs text-ink-soft">{scenario ? `Kết luận cho lĩnh vực ${scenarioLabel(scenario)}` : 'Kết luận'}</p>
      <h2 className={cn('mt-1 text-xl font-bold', tone.text)}>{STATUS_LABELS[status]}</h2>
      <p className="mt-1 max-w-prose text-sm text-ink">{STATUS_MEANING[status]}</p>
    </div>
  )
}

export function ViolationList({ violations }: { violations: Violation[] }) {
  if (!violations.length) return null
  return (
    <section aria-labelledby="violations-h">
      <h3 id="violations-h" className="text-base font-semibold">
        Quy tắc bị vi phạm ({violations.length})
      </h3>
      <ol className="mt-3 space-y-4">
        {violations.map((v) => (
          <li key={v.rule} className="sheet px-5 py-4">
            <p className="font-semibold">{v.title}</p>
            <p className="mt-2 max-w-prose text-sm">{v.detail}</p>
            <figure className="mt-3 border-l-2 border-seal pl-4">
              {v.quote && <blockquote className="font-serif text-sm text-ink">“{v.quote}”</blockquote>}
              <figcaption className="mt-1 text-xs font-semibold text-ink-soft">{v.legal_reference}</figcaption>
            </figure>
          </li>
        ))}
      </ol>
    </section>
  )
}

export function OpenQuestions({ missing }: { missing: MissingFact[] }) {
  if (!missing.length) return null
  return (
    <section aria-labelledby="missing-h">
      <h3 id="missing-h" className="text-base font-semibold">
        Câu hỏi còn mở ({missing.length})
      </h3>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
        {missing.map((m) => (
          <li key={m.fact}>{m.question}</li>
        ))}
      </ul>
    </section>
  )
}

export function ChangedRows({ changed }: { changed: ChangedFact[] }) {
  return (
    <section aria-labelledby="changed-h">
      <h3 id="changed-h" className="text-base font-semibold">
        Dữ kiện người dùng đã sửa ({changed.length})
      </h3>
      {changed.length === 0 ? (
        <p className="mt-2 text-sm text-ink-soft">Không sửa dòng nào so với máy đọc.</p>
      ) : (
        <ul className="mt-2 divide-y divide-rule border-y border-rule">
          {changed.map((c) => (
            <li key={`${c.scenario}.${c.fact}`} className="py-2 text-sm">
              <p>{c.label}</p>
              <p className="mt-1 flex flex-wrap gap-x-4 text-xs">
                <span className="text-ink-soft">
                  Máy đọc: <s>{formatValue(c.machine_value, c.label)}</s>
                </span>
                <span className="font-semibold text-pen">Đã xác nhận: {formatValue(c.confirmed_value, c.label)}</span>
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** Values the machine assumed (the text does not state them) and the person kept, said apart from read facts. */
export function ConfirmedAssumptions({ rows }: { rows: FactRow[] }) {
  if (!rows.length) return null
  return (
    <section aria-labelledby="assumed-h">
      <h3 id="assumed-h" className="text-base font-semibold">
        Mô tả không nêu, người dùng xác nhận ({rows.length})
      </h3>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
        {rows.map((r) => (
          <li key={r.name}>
            {r.label}: <span className="font-semibold text-pen">{formatValue(r.value, r.label)}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function DecisionSupportNote() {
  return (
    <p className="max-w-prose border-t border-rule pt-4 text-xs text-ink-soft">
      TrustAgent hỗ trợ ra quyết định. Kết luận chỉ dựa trên dữ kiện đã xác nhận ở bước 2 và các quy tắc đã mã hóa
      từ văn bản được trích dẫn; quy tắc chưa được luật sư rà soát. Với quyết định quan trọng, hãy hỏi ý kiến người có
      chuyên môn pháp lý.
    </p>
  )
}
