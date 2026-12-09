'use client'

import { useCallback, useEffect, useState } from 'react'
import { AuditRecord, AuditStatus, errorMessage, listAudits } from '@/lib/api'
import { AREAS, STATUSES, STATUS_LABELS, formatValue, scenarioLabel } from '@/lib/labels'
import { cn } from '@/lib/utils'
import { STATUS_TONE } from '@/components/check/VerdictView'

const PAGE = 50

export default function AuditTrailPage() {
  const [status, setStatus] = useState<AuditStatus | ''>('')
  const [area, setArea] = useState('')
  const [items, setItems] = useState<AuditRecord[] | null>(null)
  const [total, setTotal] = useState(0)
  const [problem, setProblem] = useState<string | null>(null)

  const load = useCallback(async () => {
    setProblem(null)
    setItems(null)
    try {
      const page = await listAudits({ status: status || undefined, scenario_type: area || undefined, limit: PAGE })
      setItems(page.items)
      setTotal(page.total)
    } catch (err) {
      setProblem(errorMessage(err))
      setItems([])
    }
  }, [status, area])

  useEffect(() => {
    load()
  }, [load])

  return (
    <div>
      <h1 className="text-xl font-bold">Nhật ký kiểm tra</h1>
      <p className="mt-1 max-w-prose text-sm text-ink-soft">
        Mọi lần kiểm tra đã lưu, mới nhất trước. Mỗi bản ghi cho biết kết luận dựa trên dữ kiện đã xác nhận hay chỉ dữ
        kiện máy đọc, và những dòng người dùng đã sửa.
      </p>

      <div className="mt-5 flex flex-wrap gap-4">
        <Filter id="f-status" label="Kết luận" value={status} onChange={(v) => setStatus(v as AuditStatus | '')}>
          <option value="">Tất cả</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {STATUS_LABELS[s]}
            </option>
          ))}
        </Filter>
        <Filter id="f-area" label="Lĩnh vực" value={area} onChange={setArea}>
          <option value="">Tất cả</option>
          {[...AREAS, 'unknown'].map((a) => (
            <option key={a} value={a}>
              {scenarioLabel(a)}
            </option>
          ))}
        </Filter>
      </div>

      {problem && (
        <div role="alert" className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-md border border-seal bg-seal-wash px-4 py-3">
          <p className="text-sm">
            <span className="font-semibold text-seal">Không tải được nhật ký. </span>
            {problem}
          </p>
          <button type="button" className="btn-quiet" onClick={load}>
            Thử lại
          </button>
        </div>
      )}

      <div className="mt-6" aria-live="polite" aria-busy={items === null}>
        {items === null ? (
          <p className="text-sm text-ink-soft">Đang tải nhật ký…</p>
        ) : items.length === 0 && !problem ? (
          <p className="text-sm text-ink-soft">Không có bản ghi nào khớp bộ lọc.</p>
        ) : (
          <>
            {total > 0 && (
              <p className="mb-3 text-xs text-ink-soft">
                {total > items.length ? `${items.length} bản ghi mới nhất trên tổng ${total}` : `${total} bản ghi`}
              </p>
            )}
            <ol className="space-y-3">
              {items.map((r) => (
                <Record key={r.id} record={r} />
              ))}
            </ol>
          </>
        )}
      </div>
    </div>
  )
}

function Filter({
  id,
  label,
  value,
  onChange,
  children,
}: {
  id: string
  label: string
  value: string
  onChange: (v: string) => void
  children: React.ReactNode
}) {
  return (
    <div className="w-full sm:w-auto">
      <label htmlFor={id} className="block text-xs font-semibold text-ink-soft">
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1 min-h-[44px] w-full rounded-md border border-rule-strong bg-sheet px-3 text-sm sm:w-[22rem]"
      >
        {children}
      </select>
    </div>
  )
}

function Record({ record: r }: { record: AuditRecord }) {
  const tone = STATUS_TONE[r.status]
  const when = new Date(r.created_at).toLocaleString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
  return (
    <li className={cn('sheet border-l-[6px] px-4 py-3', tone.bar)}>
      <div className="flex flex-col gap-y-1 sm:flex-row sm:items-baseline sm:justify-between sm:gap-x-4">
        <p className={cn('font-semibold', tone.text)}>{STATUS_LABELS[r.status]}</p>
        <p className="text-xs text-ink-soft">
          <time dateTime={r.created_at}>{when}</time>
        </p>
      </div>
      <p className="mt-1 text-xs text-ink-soft">
        {scenarioLabel(r.scenario_type)}. {r.basis === 'confirmed' ? 'Dữ kiện đã được xác nhận.' : 'Kiểm tra một bước, dữ kiện chưa xác nhận.'}
      </p>
      <details className="mt-2">
        <summary className="flex min-h-[44px] cursor-pointer items-center text-sm">
          <span className="line-clamp-2 font-serif">{r.user_input}</span>
        </summary>
        <div className="space-y-3 pb-2">
          <p className="whitespace-pre-wrap font-serif text-sm leading-7">{r.user_input}</p>
          {r.violations.length > 0 && (
            <ul className="list-disc pl-5 text-sm">
              {r.violations.map((v) => (
                <li key={v.rule}>
                  {v.title} <span className="text-ink-soft">({v.legal_reference})</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </details>
      {r.basis === 'confirmed' && (
        <p className="mt-1 text-xs">
          {r.changed_facts.length === 0 ? (
            <span className="text-ink-soft">Không sửa dòng nào.</span>
          ) : (
            <>
              <span className="font-semibold text-pen">Đã sửa {r.changed_facts.length} dòng: </span>
              {r.changed_facts.map((c, i) => (
                <span key={`${c.scenario}.${c.fact}`}>
                  {i > 0 && '; '}
                  {c.label} (máy đọc {formatValue(c.machine_value, c.label)}, đã sửa thành{' '}
                  {formatValue(c.confirmed_value, c.label)})
                </span>
              ))}
            </>
          )}
        </p>
      )}
    </li>
  )
}
