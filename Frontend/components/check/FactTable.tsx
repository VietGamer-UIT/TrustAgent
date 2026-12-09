'use client'

import { useId } from 'react'
import type { FactRow, FactValue, ScenarioFacts } from '@/lib/api'
import { FACT_STATUS_LABELS, asQuestion, formatValue, unitOf } from '@/lib/labels'
import { cn } from '@/lib/utils'

/** What the person has said about one fact: its value, and whether it is settled (read clearly, or chosen). */
export interface Answer {
  value: FactValue
  decided: boolean
}

export const keyOf = (scenario: string, name: string) => `${scenario}.${name}`

/** A value the machine filled in although the text does not state it ("not mentioned" read as "no"). */
export function isAssumed(row: FactRow): boolean {
  return row.used_by_rules && row.status !== 'stated' && row.value !== null
}

/** Rows the person must settle before a verdict: questions the verdict depends on, and assumed values. */
export function mustSettle(row: FactRow): boolean {
  return row.needs_answer || isAssumed(row)
}

/** The starting answer: only a value the text states clearly counts as settled. */
export function initialAnswer(row: FactRow): Answer {
  return { value: row.value, decided: row.value !== null && row.status === 'stated' }
}

interface Props {
  scenarios: ScenarioFacts[]
  answers: Record<string, Answer>
  active: ReadonlySet<string>
  onAnswer: (key: string, answer: Answer) => void
  onActivate: (keys: ReadonlySet<string> | null) => void
}

export function FactTable({ scenarios, answers, active, onAnswer, onActivate }: Props) {
  const line = (s: ScenarioFacts, row: FactRow) => (
    <FactLine
      key={row.name}
      row={row}
      rowKey={keyOf(s.scenario, row.name)}
      answer={answers[keyOf(s.scenario, row.name)]}
      active={active.has(keyOf(s.scenario, row.name))}
      onAnswer={onAnswer}
      onActivate={onActivate}
    />
  )
  return (
    <div className="space-y-6">
      {scenarios.map((s) => {
        // Rows to settle come first; the rest keep the order the rules list them in.
        const used = [...s.facts.filter(mustSettle), ...s.facts.filter((f) => f.used_by_rules && !mustSettle(f))]
        const unused = s.facts.filter((f) => !f.used_by_rules)
        return (
          <section key={s.scenario} aria-labelledby={`area-${s.scenario}`} className="sheet">
            <h3 id={`area-${s.scenario}`} className="border-b border-rule px-4 py-3 text-sm font-semibold text-ink">
              {s.label}
            </h3>
            <ul>{used.map((row) => line(s, row))}</ul>
            {unused.length > 0 && (
              <details className="border-t border-rule">
                <summary className="flex min-h-[44px] cursor-pointer items-center px-4 text-xs text-ink-soft">
                  Xem {unused.length} dữ kiện khác, không ảnh hưởng kết luận của mô tả này
                </summary>
                <ul>{unused.map((row) => line(s, row))}</ul>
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
  answer,
  active,
  onAnswer,
  onActivate,
}: {
  row: FactRow
  rowKey: string
  answer: Answer
  active: boolean
  onAnswer: (key: string, answer: Answer) => void
  onActivate: (keys: ReadonlySet<string> | null) => void
}) {
  const id = useId()
  const pending = mustSettle(row) && !answer.decided
  const assumed = isAssumed(row)
  const changed = answer.decided && answer.value !== row.value
  const activate = () => onActivate(new Set([rowKey]))
  return (
    <li
      className={cn(
        'grid gap-3 border-t border-rule px-4 py-4 first:border-t-0 md:grid-cols-[minmax(0,1fr)_auto] md:gap-6',
        pending && 'border-l-4 border-l-caution bg-caution-wash/50',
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
            <span className="font-semibold text-caution">{row.needs_answer ? 'Cần trả lời' : 'Cần xác nhận'}</span>
          )}
          <span>{FACT_STATUS_LABELS[row.status]}</span>
          {row.source === 'llm' && <span>Mô hình ngôn ngữ đề xuất</span>}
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

/** Filled black: the text states it. Filled blue: the person chose it. Dashed: the machine's unconfirmed guess. */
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
            {guess && <span className="sr-only"> (máy giả định, chưa xác nhận)</span>}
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
  const unit = unitOf(row.label)
  const unknown = answer.decided && answer.value === null
  const byPerson = answer.decided && (answer.value !== row.value || row.status !== 'stated')
  const guess = !answer.decided && typeof answer.value === 'number'
  return (
    <div className="flex flex-wrap items-stretch gap-2">
      <div
        className={cn(
          'flex min-h-[44px] min-w-0 flex-1 items-center rounded-md bg-sheet focus-within:outline focus-within:outline-[3px] focus-within:outline-offset-2 focus-within:outline-pen',
          guess ? 'border-2 border-dashed border-ink' : byPerson ? 'border border-pen' : 'border border-rule-strong',
        )}
      >
        <input
          type="number"
          inputMode="decimal"
          min={0}
          step={row.kind === 'integer' ? 1 : 'any'}
          aria-labelledby={labelledBy}
          value={typeof answer.value === 'number' ? answer.value : ''}
          placeholder={unknown ? 'Chưa rõ' : 'Nhập số'}
          onChange={(e) => {
            const raw = e.target.value
            const parsed = raw === '' ? null : Number(raw)
            if (parsed === null) onChange({ value: null, decided: false })
            else if (Number.isFinite(parsed) && parsed >= 0)
              onChange({ value: row.kind === 'integer' ? Math.trunc(parsed) : parsed, decided: true })
          }}
          className={cn('w-full min-w-0 bg-transparent px-3 text-sm outline-none', byPerson && 'font-semibold text-pen')}
        />
        {unit && <span className="pr-3 text-xs text-ink-soft">{unit}</span>}
      </div>
      {guess && (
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
        onClick={() => onChange({ value: null, decided: true })}
        className={cn(
          'min-h-[44px] rounded-md border px-3 text-sm',
          unknown ? 'border-pen bg-pen font-semibold text-white' : 'border-rule-strong bg-sheet text-ink hover:border-ink',
        )}
      >
        Chưa rõ
      </button>
    </div>
  )
}
