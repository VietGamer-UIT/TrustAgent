'use client'

import { useId, useState } from 'react'

import type { FactRow, FactValue } from '@/lib/api'
import { asQuestion, formatValue, parseAmount, unitOf } from '@/lib/labels'

/** What the person has said about one fact: its value, and whether they settled it (chose or kept it). */
export interface Answer {
  value: FactValue
  decided: boolean
  /** Typed text that is not a number of the right kind: blocks the result until fixed. */
  invalid?: boolean
}

export const keyOf = (scenario: string, name: string) => `${scenario}.${name}`

/** A value the machine filled in although the text does not state it ("not mentioned" read as "no"). */
export function isAssumed(row: FactRow): boolean {
  return row.used_by_rules && row.status !== 'stated' && row.value !== null
}

/** Rows the person settles before a result: every value the machine proposes for a fact a rule uses, every open
 *  question the result depends on, and any row the last result asked about. A used fact the machine could not
 *  read and the result does not depend on goes as unknown, which can never make it compliant. */
export function mustSettle(row: FactRow, asked: boolean): boolean {
  return asked || row.needs_answer || (row.used_by_rules && row.value !== null)
}

export const initialAnswer = (row: FactRow): Answer => ({ value: row.value, decided: false })

interface Props {
  row: FactRow
  rowKey: string
  asked: boolean
  answer: Answer
  hot: boolean
  onAnswer: (key: string, answer: Answer) => void
  onActivate: (keys: ReadonlySet<string> | null) => void
}

export function QuestionCard({ row, rowKey, asked, answer, hot, onAnswer, onActivate }: Props) {
  const id = useId()
  const required = mustSettle(row, asked)
  const open = required && !answer.decided
  const needsAnswer = (row.needs_answer || asked) && !answer.decided
  const changed = answer.decided && answer.value !== row.value && row.value !== null
  const activate = () => onActivate(new Set([rowKey]))
  return (
    <li
      className={`q${needsAnswer ? ' need' : ''}${hot ? ' hot' : ''}`}
      data-key={rowKey}
      onMouseEnter={activate}
      onMouseLeave={() => onActivate(null)}
      onFocus={activate}
      onBlur={() => onActivate(null)}
    >
      <div className="q-top">
        <p id={`${id}-q`}>{asQuestion(row.label)}</p>
        {needsAnswer ? <span className="tagw">Cần trả lời</span> : open && <span className="tagw">Cần xác nhận</span>}
      </div>
      {row.kind === 'boolean' ? (
        <Segmented labelledBy={`${id}-q`} row={row} answer={answer} onChange={(a) => onAnswer(rowKey, a)} />
      ) : (
        <NumberField labelledBy={`${id}-q`} row={row} answer={answer} onChange={(a) => onAnswer(rowKey, a)} />
      )}
      {changed && (
        <p className="was">
          Máy đọc <s>{formatValue(row.value, row.label)}</s>
          <b>Bạn đã sửa</b>
        </p>
      )}
      {!required && !answer.decided && row.value === null && (
        <p className="was">Máy không đọc được. Kết quả không cần dòng này; để trống nếu bạn không biết.</p>
      )}
    </li>
  )
}

const CHOICES: [string, FactValue][] = [
  ['Có', true],
  ['Không', false],
  ['Chưa rõ', null],
]

/** Who a settled value comes from: "kept" when the person kept what the text states, "mine" otherwise. */
const owner = (row: FactRow, value: FactValue) => (value === row.value && row.status === 'stated' ? 'kept' : 'mine')

function Segmented({ labelledBy, row, answer, onChange }: { labelledBy: string; row: FactRow; answer: Answer; onChange: (a: Answer) => void }) {
  const pick = (i: number) => onChange({ value: CHOICES[i][1], decided: true })
  const current = CHOICES.findIndex(([, v]) => answer.decided && answer.value === v)
  return (
    <div
      className="seg"
      role="radiogroup"
      aria-labelledby={labelledBy}
      onKeyDown={(e) => {
        if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) return
        e.preventDefault()
        const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : 2
        const next = ((current < 0 ? 0 : current) + step) % 3
        pick(next)
        ;(e.currentTarget.children[next] as HTMLElement | undefined)?.focus()
      }}
    >
      {CHOICES.map(([text, value], i) => {
        const checked = answer.decided && answer.value === value
        const guess = !answer.decided && value !== null && answer.value === value
        const cls = checked ? owner(row, value) : guess ? 'guess' : undefined
        const focusable = current < 0 ? i === 0 : i === current
        return (
          <button
            key={text}
            type="button"
            role="radio"
            aria-checked={checked}
            tabIndex={focusable ? 0 : -1}
            className={cls}
            onClick={() => pick(i)}
          >
            {text}
            {guess && <span className="sr"> (máy đoán, chưa xác nhận)</span>}
          </button>
        )
      })}
    </div>
  )
}

function NumberField({ labelledBy, row, answer, onChange }: { labelledBy: string; row: FactRow; answer: Answer; onChange: (a: Answer) => void }) {
  const id = useId()
  const integer = row.kind === 'integer'
  // What the person is typing; null shows the answer itself, written the way the page writes numbers ("2.000").
  const [draft, setDraft] = useState<string | null>(null)
  const unit = unitOf(row.label)
  const unknown = answer.decided && answer.value === null
  const guess = !answer.decided && typeof answer.value === 'number'
  const invalid = draft !== null && parseAmount(draft, integer) === null
  const shown = draft ?? (typeof answer.value === 'number' ? answer.value.toLocaleString('vi-VN', { maximumFractionDigits: 10 }) : '')
  const cls = invalid ? '' : guess ? 'guess' : answer.decided && !unknown ? owner(row, answer.value) : ''
  return (
    <div>
      <div className="numf">
        <label className={cls}>
          <input
            inputMode={integer ? 'numeric' : 'decimal'}
            autoComplete="off"
            aria-labelledby={unit ? `${labelledBy} ${id}-unit` : labelledBy}
            aria-invalid={invalid || undefined}
            aria-describedby={invalid ? `${id}-err` : undefined}
            placeholder={unknown ? 'Chưa rõ' : 'Nhập số'}
            value={shown}
            onChange={(e) => {
              const raw = e.target.value
              setDraft(raw)
              const parsed = parseAmount(raw, integer)
              if (parsed === undefined) onChange({ value: null, decided: false })
              else if (parsed === null) onChange({ value: answer.value, decided: false, invalid: true })
              else onChange({ value: parsed, decided: true })
            }}
            onBlur={() => !invalid && setDraft(null)}
          />
          {unit && <small id={`${id}-unit`}>{unit}</small>}
        </label>
        {guess && !invalid && (
          <button type="button" onClick={() => onChange({ value: answer.value, decided: true })}>
            Đúng
          </button>
        )}
        <button
          type="button"
          aria-pressed={unknown}
          className={unknown ? 'mine' : undefined}
          onClick={() => {
            setDraft(null)
            onChange({ value: null, decided: true })
          }}
        >
          Chưa rõ
        </button>
      </div>
      {invalid && (
        <p id={`${id}-err`} className="numerr" role="alert">
          {integer ? 'Chỉ nhập số nguyên, dấu chấm ngăn hàng nghìn: ví dụ 2.000.' : 'Chỉ nhập số: ví dụ 2.000 hoặc 2,5.'}
        </p>
      )}
    </div>
  )
}
