'use client'

import { useId } from 'react'
import type { FactRow, FactValue, ScenarioFacts } from '@/lib/api'
import { FACT_STATUS_LABELS, asQuestion, formatValue, unitOf } from '@/lib/labels'
import { cn } from '@/lib/utils'

/** What the person has said about one fact: its value, and whether they (or a clear reading) settled it. */
export interface Answer {
  value: FactValue
  decided: boolean
}

export const keyOf = (scenario: string, name: string) => `${scenario}.${name}`

/** The machine could not read it and a rule that may apply cannot decide without it: the person answers first. */
export function needsAnswer(row: FactRow): boolean {
  return row.needs_answer
}

interface Props {
  scenarios: ScenarioFacts[]
  answers: Record<string, Answer>
  active: ReadonlySet<string>
  onAnswer: (key: string, answer: Answer) => void
  onActivate: (keys: ReadonlySet<string> | null) => void
}

export function FactTable({ scenarios, answers, active, onAnswer, onActivate }: Props) {
  return (
    <div className="space-y-6">
      {scenarios.map((s) => {
        // Questions the person must answer come first; the rest keep the order the rules list them in.
        const used = [...s.facts.filter((f) => f.needs_answer), ...s.facts.filter((f) => f.used_by_rules && !f.needs_answer)]
        const unused = s.facts.filter((f) => !f.used_by_rules)
        return (
          <section key={s.scenario} aria-labelledby={`area-${s.scenario}`} className="sheet">
            <h3 id={`area-${s.scenario}`} className="border-b border-rule px-4 py-3 text-sm font-semibold text-ink">
              {s.label}
            </h3>
            <ul>
              {used.map((row) => (
                <FactLine
                  key={row.name}
                  row={row}
                  rowKey={keyOf(s.scenario, row.name)}
                  answer={answers[keyOf(s.scenario, row.name)]}
                  active={active.has(keyOf(s.scenario, row.name))}
                  onAnswer={onAnswer}
                  onActivate={onActivate}
                />
              ))}
            </ul>
            {unused.length > 0 && (
              <details className="border-t border-rule">
                <summary className="flex min-h-[44px] cursor-pointer items-center px-4 text-xs text-ink-soft">
                  {unused.length} dữ kiện không quy tắc nào dùng tới với mô tả này
                </summary>
                <ul>
                  {unused.map((row) => (
                    <FactLine
                      key={row.name}
                      row={row}
                      rowKey={keyOf(s.scenario, row.name)}
                      answer={answers[keyOf(s.scenario, row.name)]}
                      active={active.has(keyOf(s.scenario, row.name))}
                      onAnswer={onAnswer}
                      onActivate={onActivate}
                    />
                  ))}
                </ul>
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
  const open = needsAnswer(row)
  // A rule reads it but the text does not say it clearly: asked as a question, even when not required.
  const asked = open || (row.used_by_rules && row.status !== 'stated')
  const changed = answer.value !== row.value
  const waiting = open && !answer.decided
  const activate = () => onActivate(new Set([rowKey]))
  return (
    <li
      className={cn(
        'grid gap-3 border-t border-rule px-4 py-4 first:border-t-0 md:grid-cols-[minmax(0,1fr)_auto] md:gap-6',
        open && 'border-l-4 border-l-caution',
        active && 'bg-marker/40',
      )}
      onMouseEnter={activate}
      onMouseLeave={() => onActivate(null)}
      onFocus={activate}
      onBlur={() => onActivate(null)}
    >
      <div className="min-w-0">
        <p id={`${id}-q`} className={cn('text-sm', asked ? 'font-semibold' : 'font-medium')}>
          {asked ? asQuestion(row.label) : row.label}
        </p>
        <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink-soft">
          <span className={cn(row.status !== 'stated' && 'font-semibold text-caution')}>
            {FACT_STATUS_LABELS[row.status]}
          </span>
          <span>{row.source === 'llm' ? 'Mô hình ngôn ngữ đề xuất' : 'Đọc bằng từ khóa'}</span>
          {waiting && <span className="font-semibold text-caution">Cần trả lời</span>}
        </p>
        {row.evidence.length > 0 ? (
          <blockquote className="mt-2 border-l-2 border-rule-strong pl-3 font-serif text-sm text-ink">
            {row.evidence.map((e) => (
              <span key={`${e.start}-${e.end}`} className="block">
                “{e.text}”
              </span>
            ))}
          </blockquote>
        ) : (
          <p className="mt-2 text-xs text-ink-soft">Không có đoạn nào trong mô tả nói về điều này.</p>
        )}
        {changed && answer.decided && (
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
    <div role="radiogroup" aria-labelledby={labelledBy} className="grid grid-cols-3 overflow-hidden rounded-md border border-rule-strong">
      {CHOICES.map(([text, value]) => {
        const checked = answer.decided && answer.value === value
        const byPerson = checked && (value !== row.value || row.value === null)
        return (
          <label
            key={text}
            className={cn(
              'relative flex min-h-[44px] cursor-pointer items-center justify-center border-l border-rule-strong text-sm first:border-l-0 has-[:focus-visible]:outline has-[:focus-visible]:outline-[3px] has-[:focus-visible]:-outline-offset-[3px] has-[:focus-visible]:outline-pen',
              checked ? (byPerson ? 'bg-pen font-semibold text-white' : 'bg-ink font-semibold text-white') : 'bg-sheet text-ink hover:bg-paper',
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
  const byPerson = answer.decided && answer.value !== row.value
  return (
    <div className="flex items-stretch gap-2">
      <div
        className={cn(
          'flex min-h-[44px] flex-1 items-center rounded-md border bg-sheet focus-within:outline focus-within:outline-[3px] focus-within:outline-offset-2 focus-within:outline-pen',
          byPerson ? 'border-pen' : 'border-rule-strong',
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
      <button
        type="button"
        aria-pressed={unknown}
        onClick={() => onChange({ value: null, decided: true })}
        className={cn(
          'min-h-[44px] rounded-md border px-3 text-sm',
          unknown ? 'border-pen bg-pen font-semibold text-white' : 'border-rule-strong bg-sheet text-ink hover:bg-paper',
        )}
      >
        Chưa rõ
      </button>
    </div>
  )
}
