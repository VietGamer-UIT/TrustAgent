'use client'

import { useCallback, useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  RefreshCw, ScrollText, AlertTriangle, Loader2, Filter,
  ChevronDown, ChevronUp, Clock, Hash, Shield,
} from 'lucide-react'
import {
  forensicsListAudits,
  AuditRecord,
  AuditStatus,
  extractErrorMessage,
} from '@/lib/api'
import { STATUS_LABELS, STATUS_TONE, scenarioLabel } from '@/lib/labels'

const STATUSES: AuditStatus[] = ['violation', 'needs_review', 'needs_confirmation', 'compliant', 'out_of_scope']

/** Show a timestamp in Vietnam time. Timestamps without a zone are UTC. */
function formatVNTime(isoString: string): string {
  const hasTimezone = isoString.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(isoString)
  const d = new Date(hasTimezone ? isoString : `${isoString}Z`)
  if (isNaN(d.getTime())) return isoString
  return d.toLocaleString('vi-VN', {
    timeZone: 'Asia/Ho_Chi_Minh',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  })
}

function AuditCard({ item, index }: { item: AuditRecord; index: number }) {
  const [expanded, setExpanded] = useState(false)
  const tone = STATUS_TONE[item.status]

  return (
    <motion.li
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(index * 0.045, 0.4) }}
      className={`surface-glass relative overflow-hidden rounded-2xl ${tone.ring}`}
    >
      <div className="flex flex-wrap items-start gap-3 p-4 pb-3">
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <span className={`rounded-md px-2 py-0.5 text-xs font-bold ${tone.badge}`}>
              {STATUS_LABELS[item.status]}
            </span>
            {item.violations.length > 0 && (
              <span className="text-[11px] text-red-400/80">{item.violations.length} vi phạm</span>
            )}
            {item.missing_facts.length > 0 && (
              <span className="text-[11px] text-amber-400/80">thiếu {item.missing_facts.length} dữ kiện</span>
            )}
          </div>
          <p className="text-sm leading-snug text-slate-200">{item.user_input}</p>
        </div>

        <div className="ml-auto flex shrink-0 flex-col items-end gap-1 text-[11px] text-slate-500">
          <span className="flex items-center gap-1">
            <Clock className="h-3 w-3" />
            {formatVNTime(item.created_at)}
          </span>
          <span className="text-slate-600">{item.duration_ms.toFixed(0)} ms</span>
        </div>
      </div>

      <div className="mx-4 mb-3 flex flex-wrap items-center gap-3 rounded-lg border border-white/5 bg-ink-950/50 px-3 py-2 text-[11px]">
        <span className="flex items-center gap-1.5 text-teal-400/80">
          <Shield className="h-3 w-3 text-teal-500" />
          {scenarioLabel(item.scenario_type)}
        </span>
        <span className="text-slate-500">Độ tin cậy {Math.round(item.confidence * 100)}%</span>
        <span className="text-slate-500">{item.extraction_mode === 'llm' ? 'LLM' : 'Từ khóa'}</span>
        <span className="ml-auto flex items-center gap-1 text-[10px] text-slate-600">
          <Hash className="h-2.5 w-2.5" />
          {item.id.slice(0, 8)}
        </span>
      </div>

      {item.violations.length > 0 && (
        <ul className="mx-4 mb-3 space-y-1.5">
          {item.violations.map((v) => (
            <li key={v.rule} className="rounded-lg border border-red-500/20 bg-red-950/25 px-3 py-2 text-xs">
              <span className="font-semibold text-red-300">{v.title}</span>
              <span className="ml-1 text-red-400/70">· {v.legal_reference}</span>
            </li>
          ))}
        </ul>
      )}

      <button
        type="button"
        onClick={() => setExpanded((p) => !p)}
        className="flex w-full items-center justify-between border-t border-white/5 px-4 py-2.5 text-left transition hover:bg-white/[0.02]"
      >
        <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-500">
          Xem báo cáo đầy đủ
        </span>
        {expanded ? (
          <ChevronUp className="h-4 w-4 text-slate-500" />
        ) : (
          <ChevronDown className="h-4 w-4 text-slate-500" />
        )}
      </button>

      <AnimatePresence>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <pre className="mx-4 mb-4 whitespace-pre-wrap rounded-xl border border-white/5 bg-ink-950/60 p-3 font-sans text-xs leading-relaxed text-slate-400">
              {item.explanation}
            </pre>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.li>
  )
}

export default function AuditTrailPage() {
  const [items, setItems] = useState<AuditRecord[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<AuditStatus | 'all'>('all')

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await forensicsListAudits({
        limit: 50,
        status: filter === 'all' ? undefined : filter,
      })
      setItems(data.items)
      setTotal(data.total)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [filter])

  useEffect(() => {
    load()
  }, [load])

  return (
    <div className="relative mx-auto max-w-5xl px-6 py-10 md:px-10 md:py-14">
      <motion.header initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="mb-8">
        <div className="mb-3 inline-flex items-center gap-2 text-teal-400/90">
          <ScrollText className="h-5 w-5" />
          <span className="text-[11px] font-semibold uppercase tracking-[0.18em]">
            TrustAgent · Nhật ký kiểm tra
          </span>
        </div>
        <h1 className="font-display text-3xl font-bold tracking-tight text-white md:text-4xl">
          Nhật ký kiểm tra
        </h1>
        <p className="mt-2 text-sm text-slate-400">
          <span className="font-mono text-teal-300/80">{total}</span> bản ghi
          {filter !== 'all' && <> có kết luận “{STATUS_LABELS[filter]}”</>}. Mô tả đã được ẩn thông tin
          định danh trước khi lưu.
        </p>
      </motion.header>

      <div className="mb-6 flex flex-wrap items-center gap-3">
        <div className="relative">
          <Filter className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value as typeof filter)}
            className="appearance-none rounded-xl border border-white/10 bg-ink-900/80 py-2.5 pl-9 pr-8 text-sm text-slate-200 outline-none focus:border-teal-400/40"
          >
            <option value="all">Tất cả kết luận</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABELS[s]}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-3.5 py-2.5 text-sm text-slate-300 transition hover:border-teal-400/30 hover:text-teal-200"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          Làm mới
        </button>
        <span className="ml-auto text-[11px] text-slate-600">Giờ Việt Nam (GMT+7)</span>
      </div>

      {error && (
        <div className="mb-4 flex items-start gap-2 rounded-xl border border-red-500/25 bg-red-950/35 px-4 py-3 text-sm text-red-300">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {loading && items.length === 0 ? (
        <div className="flex items-center justify-center gap-3 py-24 text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin text-teal-400" />
          Đang tải…
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-white/10 bg-white/[0.02] py-20 text-center">
          <ScrollText className="mx-auto mb-3 h-8 w-8 text-slate-600" />
          <p className="text-sm text-slate-500">Chưa có bản ghi. Hãy chạy một lần kiểm chứng ở trang chính.</p>
        </div>
      ) : (
        <ul className="space-y-3">
          <AnimatePresence initial={false}>
            {items.map((item, idx) => (
              <AuditCard key={item.id} item={item} index={idx} />
            ))}
          </AnimatePresence>
        </ul>
      )}
    </div>
  )
}
