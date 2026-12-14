'use client'

import Link from 'next/link'
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'

import { Icon } from '@/components/brand/Mascot'
import { useToast } from '@/components/ui/Toast'
import { auditsByIds, errorMessage, type AuditRecord, type AuditStatus } from '@/lib/api'
import { pdfDoc, type Block } from '@/lib/export/pdf'
import { saveFile, stamp, textFile } from '@/lib/export/save'
import { xlsx, type SheetRow } from '@/lib/export/xlsx'
import { Kw, Tokens } from '@/lib/highlight'
import { readHistory } from '@/lib/history'
import { setQuery, useSlashFocus } from '@/lib/hooks'
import { STATUS_LABELS, STATUS_MEANING, STATUS_TONE, formatValue } from '@/lib/labels'
import { areaName, useRules } from '@/lib/rules'

type Filter = 'all' | 'violation' | 'needs_review' | 'compliant'
const FILTERS: [Filter, string][] = [
  ['all', 'Tất cả'],
  ['violation', 'Có vi phạm'],
  ['needs_review', 'Chưa đủ thông tin'],
  ['compliant', 'Không thấy vi phạm'],
]
const TILE_TONE: Record<Filter, string> = { all: '', violation: 't-v', needs_review: 't-open', compliant: 't-ok' }
const BATCH = 100

const matches = (f: Filter, s: AuditStatus) => f === 'all' || s === f || (f === 'needs_review' && s === 'needs_confirmation')
const firstLine = (t: string) => t.split(/(?<=[.!?])\s|\n/)[0]
const when = (iso: string) => stamp(new Date(iso)).text
const changeLine = (c: AuditRecord['changed_facts'][number]) =>
  `${c.label}: ${formatValue(c.machine_value, c.label)} thành ${formatValue(c.confirmed_value, c.label)}`
const findings = (r: AuditRecord) => [
  ...new Set([...r.violations.map((v) => `${v.title}: ${v.detail}`), ...r.missing_facts.map((m) => m.question)]),
]

export function AuditLog() {
  const { data: rules } = useRules()
  const toast = useToast()
  const [records, setRecords] = useState<AuditRecord[] | null>(null)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [area, setArea] = useState('')
  const [q, setQ] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const [menu, setMenu] = useState(false)
  const [ready, setReady] = useState(false)
  const search = useRef<HTMLInputElement>(null)
  const menuBtn = useRef<HTMLButtonElement>(null)
  const menuList = useRef<HTMLDivElement>(null)
  useSlashFocus(search)

  const load = useCallback(async () => {
    setError('')
    setRecords(null)
    const ids = readHistory()
    try {
      const all: AuditRecord[] = []
      for (let i = 0; i < ids.length; i += BATCH) all.push(...(await auditsByIds(ids.slice(i, i + BATCH))).items)
      all.sort((a, b) => b.created_at.localeCompare(a.created_at))
      setRecords(all)
    } catch (err) {
      setError(errorMessage(err))
    }
  }, [])

  useEffect(() => {
    const p = new URLSearchParams(location.search)
    const k = p.get('kq')
    if (FILTERS.some(([f]) => f === k)) setFilter(k as Filter)
    setArea(p.get('lv') ?? '')
    setQ(p.get('q') ?? '')
    setReady(true)
    load()
  }, [load])

  useEffect(() => {
    if (ready) setQuery({ kq: filter === 'all' ? '' : filter, lv: area, q: q.trim() })
  }, [ready, filter, area, q])

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (records ?? []).filter(
      (r) =>
        matches(filter, r.status) &&
        (!area || r.scenario_type === area) &&
        (!needle || `${r.user_input} ${r.violations.map((v) => v.title).join(' ')}`.toLowerCase().includes(needle)),
    )
  }, [records, filter, area, q])

  const count = (f: Filter) => (records ?? []).filter((r) => matches(f, r.status)).length
  const total = records?.length ?? 0
  const filtered = filter !== 'all' || !!area || !!q.trim()
  const clear = () => {
    setFilter('all')
    setArea('')
    setQ('')
  }

  // -- files of the rows that match the filters (DESIGN.md 11)
  const sub = () => {
    const by = [
      filter !== 'all' ? FILTERS.find(([f]) => f === filter)?.[1] : '',
      area ? areaName(rules, area) : '',
      q.trim() ? `"${q.trim()}"` : '',
    ].filter(Boolean)
    return `Xuất lúc ${stamp().text}, ${rows.length} lần kiểm tra${by.length ? `, lọc theo: ${by.join(', ')}` : ''}`
  }
  const name = (ext: string) => `nhat-ky-trustagent-${stamp().file}.${ext}`
  const toneOf = (s: AuditStatus): SheetRow['tone'] =>
    s === 'violation' ? 'violation' : s === 'compliant' ? 'compliant' : s === 'out_of_scope' ? 'idle' : 'open'
  const pdfTone = (s: AuditStatus) => (({ violation: 'seal', compliant: 'pass', out_of_scope: 'idle' }) as const)[s as 'violation'] ?? 'warn'
  const exporters = {
    xlsx: async () => {
      saveFile(
        name('xlsx'),
        xlsx(
          'Nhật ký',
          'Nhật ký kiểm tra TrustAgent',
          sub(),
          ['Thời gian', 'Kết quả', 'Lĩnh vực', 'Mô tả', 'Chỗ vi phạm hoặc câu hỏi', 'Dữ kiện bạn đã sửa'],
          [17, 20, 30, 62, 56, 40],
          rows.map((r) => ({
            cells: [when(r.created_at), STATUS_LABELS[r.status], areaName(rules, r.scenario_type), r.user_input, findings(r).join('\n'), r.changed_facts.map(changeLine).join('\n')],
            toneCol: 1,
            tone: toneOf(r.status),
          })),
        ),
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      )
      return 'file Excel'
    },
    pdf: async () => {
      const b: Block[] = [{ t: 'Nhật ký kiểm tra', w: 700, s: 44, lh: 1.2, gap: 20 }, { t: sub(), c: 'dim', s: 22, gap: 8 }, { rule: true }]
      for (const r of rows) {
        b.push(
          { t: `${STATUS_LABELS[r.status]}  ${when(r.created_at)}`, w: 700, s: 24, c: pdfTone(r.status), gap: 14 },
          { t: areaName(rules, r.scenario_type), s: 20, c: 'dim' },
          { t: r.user_input, s: 24, f: 'doc', gap: 6 },
        )
        findings(r).forEach((x) => b.push({ t: x, s: 22, bar: pdfTone(r.status), gap: 6 }))
        if (r.changed_facts.length) b.push({ t: `Đã sửa: ${r.changed_facts.map(changeLine).join('; ')}`, s: 20, c: 'soft', gap: 6 })
        b.push({ rule: true, gap: 10 })
      }
      saveFile(name('pdf'), await pdfDoc('Nhật ký kiểm tra', b), 'application/pdf')
      return 'file PDF'
    },
    txt: async () => {
      const lines = ['Nhật ký kiểm tra TrustAgent', sub(), '']
      rows.forEach((r, i) => {
        lines.push(`${i + 1}. ${STATUS_LABELS[r.status]}, ${when(r.created_at)}`, `   ${STATUS_MEANING[r.status]}`, `   Lĩnh vực: ${areaName(rules, r.scenario_type)}`, `   Mô tả: ${r.user_input}`)
        findings(r).forEach((x) => lines.push(`   ${x}`))
        if (r.changed_facts.length) lines.push(`   Đã sửa: ${r.changed_facts.map(changeLine).join('; ')}`)
        lines.push('')
      })
      lines.push('Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý.')
      saveFile(name('txt'), textFile(lines), 'text/plain;charset=utf-8')
      return 'file văn bản'
    },
  }
  const pick = async (kind: keyof typeof exporters) => {
    setMenu(false)
    menuBtn.current?.focus()
    try {
      toast(`Đã tải ${await exporters[kind]()}`)
    } catch {
      toast('Chưa tạo được file')
    }
  }

  useEffect(() => {
    if (!menu) return
    menuList.current?.querySelector<HTMLButtonElement>('button')?.focus()
    const close = (e: MouseEvent) => {
      if (!(e.target as Element).closest('.menu')) setMenu(false)
    }
    document.addEventListener('click', close)
    return () => document.removeEventListener('click', close)
  }, [menu])
  const menuKeys = (e: KeyboardEvent<HTMLDivElement>) => {
    const items = [...(menuList.current?.querySelectorAll<HTMLButtonElement>('button') ?? [])]
    const i = items.indexOf(document.activeElement as HTMLButtonElement)
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      items[(i + 1) % items.length]?.focus()
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      items[(i - 1 + items.length) % items.length]?.focus()
    } else if (e.key === 'Home') {
      e.preventDefault()
      items[0]?.focus()
    } else if (e.key === 'End') {
      e.preventDefault()
      items[items.length - 1]?.focus()
    } else if (e.key === 'Escape' || e.key === 'Tab') {
      if (e.key === 'Escape') e.preventDefault()
      setMenu(false)
      menuBtn.current?.focus()
    }
  }

  return (
    <section aria-labelledby="logH">
      <div className="pageh">
        <div>
          <h1 id="logH" tabIndex={-1}>
            Nhật ký kiểm tra
          </h1>
          <p>Nhật ký lưu trên trình duyệt này.</p>
        </div>
        <div className="menu">
          <button
            ref={menuBtn}
            className="btn"
            type="button"
            aria-haspopup="menu"
            aria-expanded={menu}
            aria-controls="expList"
            disabled={!rows.length}
            onClick={(e) => {
              e.stopPropagation()
              setMenu((m) => !m)
            }}
          >
            <Icon name="down" />
            Xuất file
          </button>
          <div className="menu-list" id="expList" role="menu" ref={menuList} hidden={!menu} onKeyDown={menuKeys}>
            <button type="button" role="menuitem" onClick={() => pick('xlsx')}>
              <span className="ext x">XLS</span>
              <span>
                Excel<small>Có lọc và màu theo kết quả</small>
              </span>
            </button>
            <button type="button" role="menuitem" onClick={() => pick('pdf')}>
              <span className="ext p">PDF</span>
              <span>
                PDF<small>Bản A4 để in hoặc gửi</small>
              </span>
            </button>
            <button type="button" role="menuitem" onClick={() => pick('txt')}>
              <span className="ext t">TXT</span>
              <span>
                Văn bản thuần<small>Dán vào email, ghi chú</small>
              </span>
            </button>
          </div>
        </div>
      </div>

      <div className="stats" role="group" aria-label="Lọc theo kết quả">
        {FILTERS.map(([f, label]) => (
          <button
            key={f}
            type="button"
            className={`stat ${TILE_TONE[f]}`}
            aria-pressed={filter === f}
            onClick={() => {
              setFilter(f)
              setOpen(null)
            }}
          >
            <b className="num-t">{count(f).toLocaleString('vi-VN')}</b>
            <span>{label}</span>
            <i style={{ width: `${total ? (count(f) / total) * 100 : 0}%` }} />
          </button>
        ))}
      </div>
      <div className="tools">
        <label className="search">
          <Icon name="search" />
          <span className="sr">Tìm trong nhật ký</span>
          <input
            ref={search}
            type="search"
            placeholder="Tìm theo nội dung mô tả hoặc quy định"
            value={q}
            onChange={(e) => {
              setQ(e.target.value)
              setOpen(null)
            }}
          />
        </label>
        <label>
          <span className="sr">Lọc theo lĩnh vực</span>
          <select
            className="sel"
            value={area}
            onChange={(e) => {
              setArea(e.target.value)
              setOpen(null)
            }}
          >
            <option value="">Mọi lĩnh vực</option>
            {(rules?.areas ?? []).map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
            <option value="unknown">Ngoài phạm vi</option>
          </select>
        </label>
      </div>

      <div className="card">
        <div className="rows-h" aria-hidden="true">
          <span>Kết quả</span>
          <span>Mô tả</span>
          <span>Lĩnh vực</span>
          <span>Thời gian</span>
        </div>
        {error ? (
          <div className="empty" role="alert">
            <p>{error}</p>
            <button className="btn" type="button" onClick={load}>
              Thử lại
            </button>
          </div>
        ) : records === null ? (
          <p className="empty" role="status">
            Đang tải nhật ký…
          </p>
        ) : !total ? (
          <div className="empty">
            <p>Chưa có lần kiểm tra nào.</p>
            <Link className="btn main" href="/">
              Kiểm tra một nghiệp vụ
            </Link>
          </div>
        ) : !rows.length ? (
          <div className="empty">
            <p>Không có lần kiểm tra nào khớp bộ lọc.</p>
            <button className="btn" type="button" onClick={clear}>
              Xóa bộ lọc
            </button>
          </div>
        ) : (
          <ol className="rows" style={{ margin: 0 }}>
            {rows.map((r) => {
              const isOpen = open === r.id
              return (
                <li key={r.id} className={STATUS_TONE[r.status]}>
                  <button className="r" type="button" aria-expanded={isOpen} aria-controls={`more-${r.id}`} onClick={() => setOpen(isOpen ? null : r.id)}>
                    <span className="st">
                      <i />
                      {STATUS_LABELS[r.status]}
                    </span>
                    <span className="d">
                      <Tokens text={firstLine(r.user_input)} />
                    </span>
                    <span className="a">
                      <span className="tagA" title={areaName(rules, r.scenario_type)}>
                        {areaName(rules, r.scenario_type)}
                      </span>
                    </span>
                    <time dateTime={r.created_at}>{when(r.created_at)}</time>
                  </button>
                  {isOpen && (
                    <div className="more" id={`more-${r.id}`}>
                      <p className="txt">
                        <Tokens text={r.user_input} />
                      </p>
                      <p className="dimt">{STATUS_MEANING[r.status]}</p>
                      {r.violations.map((v, i) => (
                        <p key={`v${i}`}>
                          <b>{v.title}:</b> <Kw text={v.detail} />
                        </p>
                      ))}
                      {[...new Set(r.missing_facts.map((m) => m.question))].map((m) => (
                        <p key={m}>{m}</p>
                      ))}
                      {r.changed_facts.length > 0 && <p>Đã sửa: {r.changed_facts.map(changeLine).join('; ')}</p>}
                    </div>
                  )}
                </li>
              )
            })}
          </ol>
        )}
      </div>
      {filtered && records && rows.length > 0 && (
        <p className="dimt" style={{ marginTop: 12, fontSize: 14 }}>
          Đang xem {rows.length} trong {total} lần kiểm tra.{' '}
          <button type="button" className="linkb" onClick={clear}>
            Xóa bộ lọc
          </button>
        </p>
      )}
    </section>
  )
}
