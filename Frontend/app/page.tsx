'use client'

import { useMemo, useRef, useState } from 'react'
import { ApiError, Extraction, FactValue, Verdict, errorMessage, extractFacts, verifyFacts } from '@/lib/api'
import { AREAS, scenarioLabel } from '@/lib/labels'
import { cn } from '@/lib/utils'
import { DocumentView, EvidenceOwner } from '@/components/check/DocumentView'
import { Answer, FactTable, initialAnswer, isAssumed, keyOf, mustSettle } from '@/components/check/FactTable'
import type { ConfirmedFact } from '@/components/check/VerdictView'
import {
  ChangedRows,
  ConfirmedFacts,
  DecisionSupportNote,
  OpenQuestions,
  StatusBlock,
  ViolationList,
} from '@/components/check/VerdictView'

type Phase = 'input' | 'reading' | 'review' | 'judging' | 'verdict'
const MAX_CHARS = 2000

const EXAMPLES = [
  'Hệ thống chấm công lưu vân tay 2.000 nhân viên, mã hóa đã bị xóa từ tháng trước, có phân quyền truy cập.',
  'Công ty phát hành trái phiếu riêng lẻ, báo cáo tài chính năm trước đã kiểm toán, chỉ bán cho nhà đầu tư chứng khoán chuyên nghiệp, công bố kết quả chào bán sau 7 ngày.',
  'Hợp đồng cung cấp dịch vụ phần mềm trị giá 500 triệu đồng, phạt vi phạm 60 triệu đồng.',
]

const STEPS: Array<[Phase[], string]> = [
  [['input', 'reading'], 'Mô tả'],
  [['review', 'judging'], 'Rà dữ kiện'],
  [['verdict'], 'Kết luận'],
]

export default function CheckPage() {
  const [text, setText] = useState('')
  const [phase, setPhase] = useState<Phase>('input')
  const [sheet, setSheet] = useState<Extraction | null>(null)
  // The description the current sheet and answers belong to: answers never carry into another description.
  const [readFor, setReadFor] = useState('')
  const [areas, setAreas] = useState<string[]>([])
  const [answers, setAnswers] = useState<Record<string, Answer>>({})
  const [verdict, setVerdict] = useState<Verdict | null>(null)
  // Rows the last verdict asked about: shown with the questions and settled by the person, even if no rule used
  // them when the text was read (a changed answer can bring a rule, and its facts, into play).
  const [asked, setAsked] = useState<ReadonlySet<string>>(new Set())
  const [sent, setSent] = useState<ConfirmedFact[]>([])
  // What failed, and what "Thử lại" does again, always with what is on screen at that moment.
  const [problem, setProblem] = useState<{ message: string; retry: 'read' | 'judge' | 'reread'; named: string[] } | null>(
    null,
  )
  const [active, setActive] = useState<ReadonlySet<string>>(new Set())
  const topRef = useRef<HTMLHeadingElement>(null)

  const show = (next: Phase) => {
    setPhase(next)
    requestAnimationFrame(() => topRef.current?.focus())
  }

  async function read(description: string, named: string[], keep: Record<string, Answer> = {}) {
    const back = phase === 'input' || phase === 'reading' ? 'input' : 'review'
    setProblem(null)
    setPhase('reading')
    const carry = description === readFor ? keep : {}
    try {
      const result = await extractFacts(description, named)
      const next: Record<string, Answer> = {}
      for (const s of result.scenarios)
        for (const f of s.facts) {
          const key = keyOf(s.scenario, f.name)
          // Only what the person settled carries over; anything else is the new reading's proposal.
          next[key] = carry[key]?.decided ? carry[key] : initialAnswer(f)
        }
      setSheet(result)
      setReadFor(description)
      setAreas(named)
      setAnswers(next)
      setVerdict(null)
      show('review')
    } catch (err) {
      setPhase(back)
      setProblem({ message: errorMessage(err), retry: 'read', named })
    }
  }

  async function judge() {
    if (!sheet) return
    const facts: Record<string, Record<string, FactValue>> = {}
    const confirmed: ConfirmedFact[] = []
    for (const s of sheet.scenarios) {
      facts[s.scenario] = {}
      for (const f of s.facts) {
        const key = keyOf(s.scenario, f.name)
        const answer = answers[key]
        // Every row the person settled, and every fact a rule uses (one left unsettled is one the verdict does not
        // depend on: it goes as unknown). Never the machine's value unless the person kept it.
        if (!answer.decided && !f.used_by_rules) continue
        const value = answer.decided ? answer.value : null
        facts[s.scenario][f.name] = value
        confirmed.push({
          key,
          label: f.label,
          value,
          changed: answer.decided && value !== f.value,
          assumed: isAssumed(f),
          unsettled: !answer.decided,
        })
      }
    }
    setProblem(null)
    setPhase('judging')
    try {
      setVerdict(await verifyFacts(sheet.extraction_id, facts))
      setSent(confirmed)
      show('verdict')
    } catch (err) {
      setPhase('review')
      const stale = err instanceof ApiError && (err.status === 404 || err.status === 409)
      setProblem({ message: errorMessage(err), retry: stale ? 'reread' : 'judge', named: areas })
    }
  }

  const rows = useMemo(() => sheet?.scenarios.flatMap((s) => s.facts.map((f) => ({ s, f }))) ?? [], [sheet])
  const unanswered = rows.filter(({ s, f }) => {
    const key = keyOf(s.scenario, f.name)
    return (mustSettle(f, asked.has(key)) && !answers[key]?.decided) || answers[key]?.invalid
  })
  const retry = () => {
    if (!problem) return
    if (problem.retry === 'judge') judge()
    else read(text, problem.retry === 'read' ? problem.named : areas, answers)
  }
  const fixFacts = () => {
    // The open questions of this verdict become rows to answer in the next reading.
    setAsked(new Set(verdict?.missing_facts.map((m) => keyOf(m.scenario || verdict.scenario, m.fact))))
    read(text, areas, answers)
  }
  const owners: EvidenceOwner[] = rows.map(({ s, f }) => ({ key: keyOf(s.scenario, f.name), label: f.label, evidence: f.evidence }))
  const missingAreas = AREAS.filter((a) => !sheet?.scenarios.some((s) => s.scenario === a))
  const current = STEPS.findIndex(([phases]) => phases.includes(phase))

  return (
    <div>
      <h1 ref={topRef} tabIndex={-1} className="text-xl font-bold outline-none">
        Kiểm tra một mô tả nghiệp vụ
      </h1>
      <ol className="no-print mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm" aria-label="Các bước">
        {STEPS.map(([, label], i) => (
          <li
            key={label}
            aria-current={i === current ? 'step' : undefined}
            className={cn('flex items-center gap-2', i === current ? 'font-semibold text-ink' : 'text-ink-soft')}
          >
            <span
              className={cn(
                'inline-flex h-7 w-7 items-center justify-center rounded-full border text-xs',
                i === current ? 'border-ink bg-ink text-white' : i < current ? 'border-ink text-ink' : 'border-rule-strong',
              )}
            >
              {i + 1}
            </span>
            {label}
          </li>
        ))}
      </ol>

      {problem && (
        <div role="alert" className="no-print mt-6 flex max-w-3xl flex-wrap items-center justify-between gap-3 rounded-md border border-caution bg-caution-wash px-4 py-3">
          <p className="text-sm text-ink">
            <span className="font-semibold text-caution">Chưa thực hiện được. </span>
            {problem.message}
          </p>
          <button type="button" className="btn-quiet" onClick={retry}>
            Thử lại
          </button>
        </div>
      )}

      {(phase === 'input' || phase === 'reading') && (
        <section className="mt-6 max-w-3xl" aria-labelledby="input-h">
          <h2 id="input-h" className="sr-only">
            Bước 1: mô tả
          </h2>
          <label htmlFor="description" className="block text-sm font-semibold">
            Mô tả hành vi hoặc giao dịch
          </label>
          <p id="description-hint" className="mt-1 text-xs text-ink-soft">
            Viết như khi trình bày với kế toán trưởng: làm gì, với dữ liệu hay khoản tiền nào, đã có biện pháp gì. Số
            điện thoại, số tài khoản, tên người sau “Ông”, “Bà”… được che trước khi lưu.
          </p>
          <textarea
            id="description"
            aria-describedby="description-hint description-count"
            value={text}
            maxLength={MAX_CHARS}
            onChange={(e) => setText(e.target.value)}
            rows={7}
            disabled={phase === 'reading'}
            className="mt-3 block w-full rounded-md border border-rule-strong bg-sheet p-4 font-serif text-base leading-8 text-ink placeholder:text-ink-soft disabled:bg-paper"
            placeholder="Ví dụ: Công ty phát hành trái phiếu riêng lẻ 100 tỷ đồng, báo cáo tài chính năm trước chưa được kiểm toán."
          />
          <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
            <p id="description-count" className="text-xs text-ink-soft">
              {text.length.toLocaleString('vi-VN')}/{MAX_CHARS.toLocaleString('vi-VN')} ký tự
            </p>
            <button
              type="button"
              className="btn-primary"
              disabled={text.trim().length < 5 || phase === 'reading'}
              onClick={() => {
                setAsked(new Set())
                read(text, [], {})
              }}
            >
              {phase === 'reading' ? 'Đang đọc mô tả…' : 'Đọc dữ kiện'}
            </button>
          </div>
          <p className="sr-only" aria-live="polite">
            {phase === 'reading' ? 'Đang đọc mô tả' : ''}
          </p>
          {phase === 'input' && !text && (
            <div className="mt-8 border-t border-rule pt-4">
              <p className="text-xs font-semibold text-ink-soft">Chưa có mô tả? Thử một ví dụ:</p>
              <ul className="mt-2 space-y-2">
                {EXAMPLES.map((example) => (
                  <li key={example}>
                    <button
                      type="button"
                      onClick={() => setText(example)}
                      className="min-h-[44px] w-full rounded-md border border-rule bg-sheet px-3 py-2 text-left font-serif text-sm text-ink hover:border-ink"
                    >
                      {example}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {(phase === 'review' || phase === 'judging') && sheet && (
        <section className="mt-6" aria-labelledby="review-h">
          <h2 id="review-h" className="text-lg font-semibold">
            Rà dữ kiện máy đã đọc
          </h2>
          <p className="mt-1 max-w-prose text-sm text-ink-soft">
            Mỗi dòng là một dữ kiện các quy tắc cần, kèm đoạn chữ máy dựa vào. Ô viền đứt là giá trị máy đề xuất: bấm vào
            để giữ, hoặc chọn giá trị khác. Nền đen là giá trị mô tả nêu rõ mà bạn giữ; nền xanh là giá trị bạn chọn khác
            hoặc trả lời cho điều mô tả không nêu. Mọi dòng phải được xác nhận trước khi xem kết luận. Trỏ hoặc chuyển tới
            một dòng để thấy đoạn chữ tương ứng trong mô tả.
          </p>
          <div className="mt-5 grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
            <div className="lg:sticky lg:top-6 lg:self-start">
              <div className="sheet px-5 py-4">
                <h3 className="text-xs font-semibold text-ink-soft">Mô tả (đã che dữ liệu cá nhân)</h3>
                <div className="mt-2">
                  <DocumentView text={sheet.redacted_text} owners={owners} active={active} onActivate={(k) => setActive(k ?? new Set())} />
                </div>
              </div>
            </div>
            <div>
              {sheet.scenarios.length === 0 ? (
                <div className="sheet px-5 py-4">
                  <p className="font-semibold">Máy không nhận ra lĩnh vực nào trong mô tả này.</p>
                  <p className="mt-1 text-sm text-ink-soft">
                    Nếu mô tả thuộc một lĩnh vực bên dưới, chọn lĩnh vực đó để máy đọc dữ kiện. Nếu không, kết luận sẽ là
                    ngoài phạm vi kiểm tra.
                  </p>
                </div>
              ) : (
                <FactTable
                  scenarios={sheet.scenarios}
                  answers={answers}
                  asked={asked}
                  active={active}
                  onAnswer={(key, answer) => setAnswers((prev) => ({ ...prev, [key]: answer }))}
                  onActivate={(k) => setActive(k ?? new Set())}
                />
              )}
              {missingAreas.length > 0 && (
                <AddArea
                  areas={missingAreas}
                  disabled={phase === 'judging'}
                  onAdd={(area) => read(text, [...new Set([...areas, ...sheet.scenarios.map((s) => s.scenario), area])], answers)}
                />
              )}
            </div>
          </div>
          <div className="no-print sticky bottom-0 mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-rule-strong bg-paper py-3">
            <p id="remaining" className={cn('text-sm', unanswered.length ? 'font-semibold text-caution' : 'text-ink-soft')} aria-live="polite">
              {unanswered.length
                ? `Còn ${unanswered.length} dòng cần trả lời hoặc xác nhận (chọn “Chưa rõ” nếu không biết).`
                : 'Đã đủ dữ kiện để kết luận.'}
            </p>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-quiet" onClick={() => show('input')} disabled={phase === 'judging'}>
                Sửa mô tả
              </button>
              <button
                type="button"
                className="btn-primary"
                aria-describedby="remaining"
                disabled={unanswered.length > 0 || phase === 'judging'}
                onClick={judge}
              >
                {phase === 'judging' ? 'Đang kết luận…' : 'Xem kết luận'}
              </button>
            </div>
          </div>
        </section>
      )}

      {phase === 'verdict' && verdict && sheet && (
        <section className="mt-6 max-w-4xl space-y-6" aria-label="Bước 3: kết luận">
          <StatusBlock status={verdict.status} scenario={verdict.status === 'out_of_scope' ? undefined : verdict.scenario} />
          {sent.some((f) => f.assumed && !f.changed) && (
            <p className="text-sm text-ink">
              {sent.filter((f) => f.assumed && !f.changed).length} dữ kiện mô tả không nêu, do người dùng trả lời; xem danh
              sách dữ kiện bên dưới.
            </p>
          )}
          <ViolationList violations={verdict.violations} />
          <OpenQuestions missing={verdict.missing_facts} />
          <ChangedRows changed={verdict.changed_facts} />
          <ConfirmedFacts facts={sent} />
          <section aria-labelledby="doc-h">
            <h3 id="doc-h" className="text-base font-semibold">
              Mô tả đã kiểm tra
            </h3>
            <p className="mt-2 max-w-prose whitespace-pre-wrap font-serif text-sm leading-7">{sheet.redacted_text}</p>
            <p className="mt-1 text-xs text-ink-soft">
              Lĩnh vực: {sheet.scenarios.map((s) => scenarioLabel(s.scenario)).join('; ') || 'không có'}. Mã kiểm tra:{' '}
              {verdict.audit_id}
            </p>
          </section>
          <DecisionSupportNote />
          <div className="no-print flex flex-wrap gap-2">
            <button type="button" className="btn-quiet" onClick={() => window.print()}>
              In kết quả
            </button>
            <button type="button" className="btn-quiet" onClick={fixFacts}>
              Sửa dữ kiện
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={() => {
                setText('')
                setAsked(new Set())
                setAnswers({})
                setSent([])
                setReadFor('')
                setSheet(null)
                setVerdict(null)
                show('input')
              }}
            >
              Kiểm tra mô tả khác
            </button>
          </div>
        </section>
      )}
    </div>
  )
}

function AddArea({ areas, disabled, onAdd }: { areas: string[]; disabled: boolean; onAdd: (area: string) => void }) {
  const [area, setArea] = useState(areas[0])
  const chosen = areas.includes(area) ? area : areas[0]
  return (
    <div className="no-print mt-4 flex flex-col gap-2 sm:flex-row sm:items-end">
      <div className="min-w-0 flex-1">
        <label htmlFor="add-area" className="block text-xs font-semibold text-ink-soft">
          Mô tả còn thuộc lĩnh vực khác?
        </label>
        <select
          id="add-area"
          value={chosen}
          onChange={(e) => setArea(e.target.value)}
          className="mt-1 min-h-[44px] w-full rounded-md border border-rule-strong bg-sheet px-3 text-sm"
        >
          {areas.map((a) => (
            <option key={a} value={a}>
              {scenarioLabel(a)}
            </option>
          ))}
        </select>
      </div>
      <button type="button" className="btn-quiet" disabled={disabled} onClick={() => onAdd(chosen)}>
        Đọc thêm lĩnh vực này
      </button>
    </div>
  )
}
