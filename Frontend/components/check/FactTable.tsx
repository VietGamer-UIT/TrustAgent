'use client'

import { useId, useState } from 'react'
import type { FactRow, FactValue, ScenarioFacts } from '@/lib/api'
import { FACT_STATUS_LABELS, asQuestion, formatValue, parseAmount, unitOf } from '@/lib/labels'
import { cn } from '@/lib/utils'

/** What the person has said about one fact: its value, and whether they settled it (chose or kept it). */
export interface Answer {
  value: FactValue
  decided: boolean
  /** Typed text that is not a number of the right kind: blocks the verdict until fixed. */
  invalid?: boolean
}

export const keyOf = (scenario: string, name: string) => `${scenario}.${name}`

/** A value the machine filled in although the text does not state it ("not mentioned" read as "no"). */
export function isAssumed(row: FactRow): boolean {
  return row.used_by_rules && row.status !== 'stated' && row.value !== null
}

/** Rows the person settles before a verdict: every value the machine proposes for a fact a rule uses (even one it
 *  read as stated), every open question the verdict depends on, and any row the last verdict asked about. A used
 *  fact the machine could not read and the verdict does not depend on goes as unknown, which cannot make it
 *  compliant. */
export function mustSettle(row: FactRow, asked: boolean): boolean {
  return asked || row.needs_answer || (row.used_by_rules && row.value !== null)
}

/** The starting answer: the machine's proposal, not yet confirmed by anyone. */
export function initialAnswer(row: FactRow): Answer {
  return { value: row.value, decided: false }
}

interface Props {
  scenarios: ScenarioFacts[]
  answers: Record<string, Answer>
  asked: ReadonlySet<string>
  active: ReadonlySet<string>
  onAnswer: (key: string, answer: Answer) => void
  onActivate: (keys: ReadonlySet<string> | null) => void
}

export function FactTable({ scenarios, answers, asked, active, onAnswer, onActivate }: Props) {
  const line = (s: ScenarioFacts, row: FactRow) => (
    <FactLine
      key={row.name}
      row={row}
      rowKey={keyOf(s.scenario, row.name)}
      asked={asked.has(keyOf(s.scenario, row.name))}
      answer={answers[keyOf(s.scenario, row.name)]}
      active={active.has(keyOf(s.scenario, row.name))}
      onAnswer={onAnswer}
      onActivate={onActivate}
    />
  )
  return (
    <div className="space-y-6">
      {scenarios.map((s) => {
        const isAsked = (f: FactRow) => asked.has(keyOf(s.scenario, f.name))
        // Questions first (open for the verdict, or asked by the last one), then the rows to confirm.
        const first = (f: FactRow) => f.needs_answer || isAsked(f)
        const shown = [...s.facts.filter(first), ...s.facts.filter((f) => f.used_by_rules && !first(f))]
        const rest = s.facts.filter((f) => !f.used_by_rules && !isAsked(f))
        return (
          <section key={s.scenario} aria-labelledby={`area-${s.scenario}`} className="sheet">
            <h3 id={`area-${s.scenario}`} className="border-b border-rule px-4 py-3 text-sm font-semibold text-ink">
              {s.label}
            </h3>
            <ul>{shown.map((row) => line(s, row))}</ul>
            {rest.length > 0 && (
              <details className="border-t border-rule">
                <summary className="flex min-h-[44px] cursor-pointer items-center px-4 text-xs text-ink-soft">
                  Xem {rest.length} dữ kiện khác, không ảnh hưởng kết luận của mô tả này
                </summary>
                <ul>{rest.map((row) => line(s, row))}</ul>
              </details>
            )}
          </section>
        )
      })}
    </div>
  )
}

function FactLine({
  row,
  rowKey,
  asked,
  answer,
  active,
  onAnswer,
  onActivate,
}: {
  row: FactRow
  rowKey: string
  asked: boolean
  answer: Answer
  active: boolean
  onAnswer: (key: string, answer: Answer) => void
  onActivate: (keys: ReadonlySet<string> | null) => void
}) {
  const id = useId()
  const pending = mustSettle(row, asked) && !answer.decided
  const assumed = isAssumed(row)
  const changed = answer.decided && answer.value !== row.value
  const activate = () => onActivate(new Set([rowKey]))
  return (
    <li
      className={cn(
        'grid gap-3 border-t border-rule px-4 py-4 first:border-t-0 md:grid-cols-[minmax(0,1fr)_auto] md:gap-6',
        pending && (row.needs_answer || asked ? 'border-l-4 border-l-caution bg-caution-wash/50' : 'border-l-4 border-l-rule-strong'),
        active && 'bg-marker/40',
      )}
      onMouseEnter={activate}
      onMouseLeave={() => onActivate(null)}
      onFocus={activate}
      onBlur={() => onActivate(null)}
    >
      <div className="min-w-0">
        <p id={`${id}-q`} className={cn('text-sm', pending ? 'font-semibold' : 'font-medium')}>
          {asQuestion(row.label)}
        </p>
        <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink-soft">
          {pending && (
            <span className="font-semibold text-caution">{row.needs_answer || asked ? 'Cần trả lời' : 'Cần xác nhận'}</span>
          )}
          <span>{FACT_STATUS_LABELS[row.status]}</span>
          <span>Nguồn: {row.source === 'llm' ? 'mô hình ngôn ngữ' : 'bộ đọc từ khóa'}</span>
        </p>
        {row.evidence.length > 0 && (
          <blockquote className="mt-2 border-l-2 border-rule-strong pl-3 font-serif text-sm text-ink">
            {row.evidence.map((e) => (
              <span key={`${e.start}-${e.end}`} className="block">
                “{e.text}”
              </span>
            ))}
          </blockquote>
        )}
        {assumed && !answer.decided && (
          <p className="mt-2 text-xs text-ink">
            Máy giả định <strong>{formatValue(row.value, row.label)}</strong> vì mô tả không nêu. Chọn một câu trả lời để
            xác nhận.
          </p>
        )}
        {!pending && !answer.decided && row.used_by_rules && row.value === null && (
          <p className="mt-2 text-xs text-ink-soft">
            Máy không đọc được. Với các giá trị máy đọc, kết luận không cần dòng này; để “Chưa rõ” nếu bạn không nhập.
          </p>
        )}
        {changed && (
          <p className="mt-2 text-xs">
            <span className="text-ink-soft">Máy đọc: </span>
            <s className="text-ink-soft">{formatValue(row.value, row.label)}</s>
            <span className="ml-2 font-semibold text-pen">Đã sửa: {formatValue(answer.value, row.label)}</span>
          </p>
        )}
      </div>
      <div className="md:w-[19rem]">
        {row.kind === 'boolean' ? (
          <BooleanChoice labelledBy={`${id}-q`} row={row} answer={answer} onChange={(a) => onAnswer(rowKey, a)} />
        ) : (
          <NumberEntry labelledBy={`${id}-q`} row={row} answer={answer} onChange={(a) => onAnswer(rowKey, a)} />
        )}
      </div>
    </li>
  )
}

const CHOICES: Array<[string, FactValue]> = [
  ['Có', true],
  ['Không', false],
  ['Chưa rõ', null],
]

/** Dashed: the machine's proposal, not confirmed yet. Filled black: the person kept what the text states.
 *  Filled blue: the person chose another value, or one the text does not state. */
function BooleanChoice({
  labelledBy,
  row,
  answer,
  onChange,
}: {
  labelledBy: string
  row: FactRow
  answer: Answer
  onChange: (a: Answer) => void
}) {
  const name = useId()
  return (
    <div role="radiogroup" aria-labelledby={labelledBy} className="grid grid-cols-3 gap-1">
      {CHOICES.map(([text, value]) => {
        const checked = answer.decided && answer.value === value
        const byPerson = checked && (value !== row.value || row.status !== 'stated')
        const guess = !answer.decided && value !== null && answer.value === value
        return (
          <label
            key={text}
            className={cn(
              'relative flex min-h-[44px] cursor-pointer items-center justify-center rounded-md border text-sm has-[:focus-visible]:outline has-[:focus-visible]:outline-[3px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-pen',
              checked
                ? byPerson
                  ? 'border-pen bg-pen font-semibold text-white'
                  : 'border-ink bg-ink font-semibold text-white'
                : guess
                  ? 'border-2 border-dashed border-ink bg-sheet font-semibold text-ink'
                  : 'border-rule-strong bg-sheet text-ink hover:border-ink',
            )}
          >
            <input
              type="radio"
              name={name}
              className="sr-only"
              checked={checked}
              onChange={() => onChange({ value, decided: true })}
            />
            {text}
            {guess && <span className="sr-only"> (máy đề xuất, chưa xác nhận)</span>}
          </label>
        )
      })}
    </div>
  )
}

function NumberEntry({
  labelledBy,
  row,
  answer,
  onChange,
}: {
  labelledBy: string
  row: FactRow
  answer: Answer
  onChange: (a: Answer) => void
}) {
  const id = useId()
  const integer = row.kind === 'integer'
  // What the person is typing; null shows the answer itself, written the way the UI writes numbers ("2.000").
  const [draft, setDraft] = useState<string | null>(null)
  const unit = unitOf(row.label)
  const unknown = answer.decided && answer.value === null
  const byPerson = answer.decided && (answer.value !== row.value || row.status !== 'stated')
  const guess = !answer.decided && typeof answer.value === 'number'
  const invalid = draft !== null && parseAmount(draft, integer) === null
  const shown = draft ?? (typeof answer.value === 'number' ? answer.value.toLocaleString('vi-VN', { maximumFractionDigits: 10 }) : '')
  return (
    <div>
      <div className="flex flex-wrap items-stretch gap-2">
        <div
          className={cn(
            'flex min-h-[44px] min-w-0 flex-1 items-center rounded-md bg-sheet focus-within:outline focus-within:outline-[3px] focus-within:outline-offset-2 focus-within:outline-pen',
            invalid
              ? 'border-2 border-seal'
              : guess
                ? 'border-2 border-dashed border-ink'
                : byPerson
                  ? 'border-2 border-pen'
                  : answer.decided
                    ? 'border-2 border-ink'
                    : 'border border-rule-strong',
          )}
        >
          <input
            type="text"
            inputMode={integer ? 'numeric' : 'decimal'}
            autoComplete="off"
            aria-labelledby={unit ? `${labelledBy} ${id}-unit` : labelledBy}
            aria-invalid={invalid || undefined}
            aria-describedby={invalid ? `${id}-error` : undefined}
            value={shown}
            placeholder={unknown ? 'Chưa rõ' : 'Nhập số'}
            onChange={(e) => {
              const raw = e.target.value
              setDraft(raw)
              const parsed = parseAmount(raw, integer)
              // An empty box or a value that is not a number of the right kind settles nothing.
              if (parsed === undefined) onChange({ value: null, decided: false })
              else if (parsed === null) onChange({ value: answer.value, decided: false, invalid: true })
              else onChange({ value: parsed, decided: true })
            }}
            onBlur={() => !invalid && setDraft(null)}
            className={cn(
              'w-full min-w-0 bg-transparent px-3 text-sm outline-none',
              answer.decided && 'font-semibold',
              byPerson && 'text-pen',
            )}
          />
          {unit && (
            <span id={`${id}-unit`} className="pr-3 text-xs text-ink-soft">
              {unit}
            </span>
          )}
        </div>
        {guess && !invalid && (
          <button
            type="button"
            onClick={() => onChange({ value: answer.value, decided: true })}
            className="min-h-[44px] rounded-md border border-rule-strong bg-sheet px-3 text-sm text-ink hover:border-ink"
          >
            Đúng
          </button>
        )}
        <button
          type="button"
          aria-pressed={unknown}
          onClick={() => {
            setDraft(null)
            onChange({ value: null, decided: true })
          }}
          className={cn(
            'min-h-[44px] rounded-md border px-3 text-sm',
            unknown ? 'border-pen bg-pen font-semibold text-white' : 'border-rule-strong bg-sheet text-ink hover:border-ink',
          )}
        >
          Chưa rõ
        </button>
      </div>
      {invalid && (
        <p id={`${id}-error`} className="mt-1 text-xs font-semibold text-seal">
          {integer ? 'Chỉ nhập số nguyên, dấu chấm ngăn hàng nghìn: ví dụ 2.000.' : 'Chỉ nhập số: ví dụ 2.000 hoặc 2,5.'}
        </p>
      )}
    </div>
  )
}
