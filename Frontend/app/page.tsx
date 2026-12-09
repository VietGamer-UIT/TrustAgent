'use client'

import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Shield, Play, Loader2, CheckCircle2, XCircle, AlertTriangle, HelpCircle,
  Sparkles, Zap, Scale, Clock,
} from 'lucide-react'
import {
  forensicsVerify,
  AuditResult,
  AuditStatus,
  MissingFact,
  Violation,
  extractErrorMessage,
} from '@/lib/api'
import { STATUS_LABELS, STATUS_TONE, scenarioLabel } from '@/lib/labels'

// Each example was run through the keyword engine; the comment is its result.
const EXAMPLES = [
  {
    label: 'Sinh trắc học', // violation: DP-ACCESS
    text: 'Hệ thống xử lý vân tay 500 nhân viên, chưa có phân quyền truy cập',
  },
  {
    label: 'Chưa thấy vi phạm', // needs_confirmation (one-step answers never read compliant)
    text: 'Hệ thống chấm công bằng vân tay nhân viên, có phân quyền truy cập và mã hóa AES-256',
  },
  {
    label: 'Chậm nộp thuế', // violation: TAX-LATE-PAYMENT
    text: 'Doanh nghiệp chậm nộp thuế 10 ngày',
  },
  {
    label: 'Trái phiếu', // violation: BOND-AUDITED-FS
    text: 'Phát hành trái phiếu riêng lẻ 100 tỷ, chưa kiểm toán báo cáo tài chính',
  },
  {
    label: 'Thiếu dữ kiện', // needs_review: asks for the breached value
    text: 'Hợp đồng mua bán trị giá 500 triệu, phạt vi phạm 30 triệu',
  },
]

const STATUS_ICON: Record<AuditStatus, typeof CheckCircle2> = {
  violation: XCircle,
  compliant: CheckCircle2,
  needs_review: HelpCircle,
  needs_confirmation: HelpCircle,
  out_of_scope: AlertTriangle,
}

function ViolationCards({ violations }: { violations: Violation[] }) {
  if (violations.length === 0) return null
  return (
    <div>
      <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
        {violations.length} quy tắc bị vi phạm
      </p>
      <ul className="space-y-3">
        {violations.map((v, i) => (
          <motion.li
            key={v.rule}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.06 + i * 0.05 }}
            className="rounded-xl border border-red-500/25 bg-red-950/30 px-4 py-3.5"
          >
            <p className="text-sm font-semibold text-red-300">{v.title}</p>
            <p className="mt-2 text-sm leading-relaxed text-slate-300">{v.detail}</p>
            <p className="mt-2 text-xs text-slate-500">
              Căn cứ: {v.legal_reference} <span className="font-mono text-slate-600">· {v.rule}</span>
            </p>
          </motion.li>
        ))}
      </ul>
    </div>
  )
}

function MissingFacts({ facts }: { facts: MissingFact[] }) {
  if (facts.length === 0) return null
  return (
    <div className="rounded-xl border border-amber-400/20 bg-amber-950/20 px-4 py-3.5">
      <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-amber-300/80">
        Cần bổ sung để kết luận
      </p>
      <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-slate-300">
        {facts.map((f) => (
          <li key={f.fact}>{f.question}</li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-slate-500">Thêm các thông tin này vào mô tả rồi kiểm tra lại.</p>
    </div>
  )
}

export default function ForensicsPage() {
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<AuditResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  const runVerify = async () => {
    if (input.trim().length < 3) {
      setError('Vui lòng nhập mô tả hoạt động (ít nhất 3 ký tự).')
      return
    }
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const data = await forensicsVerify(input.trim())
      setResult(data)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }


  return (
    <div className="relative mx-auto max-w-5xl px-6 py-10 md:px-10 md:py-14">
      <motion.header
        initial={{ opacity: 0, y: 18 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
        className="mb-10"
      >
        <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-teal-400/20 bg-teal-400/10 px-3 py-1 text-[11px] font-medium uppercase tracking-[0.18em] text-teal-300">
          <Sparkles className="h-3.5 w-3.5" />
          TrustAgent · Forensics
        </div>
        <h1 className="font-display text-4xl font-bold tracking-tight text-white md:text-5xl">
          Kiểm chứng pháp lý
          <span className="block bg-gradient-to-r from-teal-300 via-cyan-300 to-sky-400 bg-clip-text text-transparent">
            bằng toán học Z3
          </span>
        </h1>
        <p className="mt-4 max-w-2xl text-base leading-relaxed text-slate-400">
          Mô tả hoạt động bằng tiếng Việt. TrustAgent trích dữ kiện, đối chiếu với các quy tắc có
          căn cứ trong văn bản luật, rồi dùng Z3 kết luận: vi phạm, tuân thủ, hoặc còn thiếu dữ kiện.
        </p>

        <div className="mt-5 flex flex-wrap gap-4 text-xs text-slate-500">
          {[
            { icon: Zap, t: 'Hiểu ngôn ngữ' },
            { icon: Scale, t: 'Tra cứu luật' },
            { icon: Shield, t: 'Chứng minh Z3' },
          ].map(({ icon: Icon, t }) => (
            <span
              key={t}
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/5 bg-white/[0.03] px-2.5 py-1.5"
            >
              <Icon className="h-3.5 w-3.5 text-teal-400/80" />
              {t}
            </span>
          ))}
        </div>
      </motion.header>

      <motion.section
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.08, duration: 0.5 }}
        className="surface-glass relative overflow-hidden rounded-2xl p-5 md:p-7"
      >
        <label className="mb-2 block text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
          Mô tả hoạt động cần kiểm chứng
        </label>
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) runVerify()
          }}
          rows={4}
          placeholder="Ví dụ: Hệ thống xử lý vân tay nhân viên, chưa có phân quyền truy cập…"
          className="w-full resize-none rounded-xl border border-white/10 bg-ink-950/70 px-4 py-3.5 text-sm leading-relaxed text-slate-100 placeholder:text-slate-600 outline-none transition focus:border-teal-400/40 focus:ring-2 focus:ring-teal-400/20"
        />

        <div className="mt-4 flex flex-wrap gap-2">
          {EXAMPLES.map((ex, i) => (
            <motion.button
              key={ex.label}
              type="button"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.12 + i * 0.04 }}
              onClick={() => setInput(ex.text)}
              className="rounded-lg border border-white/8 bg-white/[0.03] px-3 py-1.5 text-left text-xs text-slate-400 transition hover:border-teal-400/30 hover:bg-teal-400/5 hover:text-teal-200"
            >
              <span className="mr-1.5 font-medium text-teal-500/80">{ex.label}</span>
              {ex.text.length > 42 ? `${ex.text.slice(0, 42)}…` : ex.text}
            </motion.button>
          ))}
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={runVerify}
            disabled={loading}
            className="group relative inline-flex items-center gap-2 overflow-hidden rounded-xl bg-gradient-to-r from-teal-500 to-cyan-500 px-6 py-3 text-sm font-semibold text-ink-950 shadow-[0_0_28px_rgba(45,212,191,0.25)] transition hover:brightness-110 disabled:opacity-60"
          >
            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-4 w-4 transition group-hover:translate-x-0.5" />
            )}
            {loading ? 'Đang kiểm chứng…' : 'Kiểm chứng ngay'}
          </button>
          <span className="text-[11px] text-slate-600">Ctrl / ⌘ + Enter</span>
        </div>
      </motion.section>

      <AnimatePresence mode="wait">
        {error && (
          <motion.div
            key="err"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className="mt-5 flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-950/40 px-4 py-3 text-sm text-red-300"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            {error}
          </motion.div>
        )}

        {result && (() => {
          const tone = STATUS_TONE[result.status]
          const Icon = STATUS_ICON[result.status]
          return (
            <motion.div
              key="res"
              initial={{ opacity: 0, y: 20, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
              className="mt-6 space-y-4"
            >
              <div className={`surface-glass relative overflow-hidden rounded-2xl p-6 ${tone.ring}`}>
                <div className={`absolute -right-8 -top-8 h-40 w-40 rounded-full blur-3xl ${tone.glow}`} />

                <div className="relative flex flex-wrap items-center gap-4">
                  <Icon className={`h-10 w-10 ${tone.text}`} />
                  <div>
                    <p className={`font-display text-2xl font-bold tracking-tight ${tone.text}`}>
                      {STATUS_LABELS[result.status]}
                    </p>
                    <p className="mt-1 text-sm text-slate-400">{scenarioLabel(result.scenario)}</p>
                    <p className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {result.duration_ms.toFixed(0)} ms
                      </span>
                      <span title="Tỷ lệ dữ kiện cần cho các quy tắc đã có trong mô tả; khi trích bằng LLM, lấy mức thấp hơn giữa tỷ lệ này và độ tin cậy LLM tự báo">
                        Độ tin cậy {Math.round(result.confidence * 100)}%
                      </span>
                      <span>{result.extraction_mode === 'llm' ? 'Trích bằng LLM' : 'Trích bằng từ khóa'}</span>
                      <span className="font-mono">#{result.audit_id.slice(0, 8)}</span>
                    </p>
                  </div>
                </div>

                <div className="relative mt-5 rounded-xl border border-white/5 bg-ink-950/50 p-4">
                  <p className="mb-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">
                    Báo cáo kiểm chứng
                  </p>
                  <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-300">
                    {result.explanation}
                  </pre>
                </div>
              </div>

              <ViolationCards violations={result.violations} />
              <MissingFacts facts={result.missing_facts} />
            </motion.div>
          )
        })()}
      </AnimatePresence>
    </div>
  )
}
