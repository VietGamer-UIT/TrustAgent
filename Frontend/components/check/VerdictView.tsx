'use client'

import type { AuditStatus, ChangedFact, MissingFact, Violation } from '@/lib/api'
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
      <p className="text-xs text-ink-soft">Kết luận{scenario ? `, ${scenarioLabel(scenario)}` : ''}</p>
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
              <blockquote className="font-serif text-sm italic text-ink">“{v.quote}”</blockquote>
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
        <p className="mt-2 text-sm text-ink-soft">Không sửa dòng nào: kết luận dựa trên dữ kiện máy đọc, đã được xác nhận.</p>
      ) : (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[32rem] border-collapse text-sm">
            <thead>
              <tr className="border-b border-rule-strong text-left text-xs text-ink-soft">
                <th scope="col" className="py-2 pr-4 font-medium">Dữ kiện</th>
                <th scope="col" className="py-2 pr-4 font-medium">Máy đọc</th>
                <th scope="col" className="py-2 font-medium">Đã xác nhận</th>
              </tr>
            </thead>
            <tbody>
              {changed.map((c) => (
                <tr key={`${c.scenario}.${c.fact}`} className="border-b border-rule align-top">
                  <th scope="row" className="py-2 pr-4 text-left font-normal">
                    {c.label}
                  </th>
                  <td className="py-2 pr-4 text-ink-soft">
                    <s>{formatValue(c.machine_value, c.label)}</s>
                  </td>
                  <td className="py-2 font-semibold text-pen">{formatValue(c.confirmed_value, c.label)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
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
