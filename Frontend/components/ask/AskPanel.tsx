'use client'
import { useEffect, useRef, useState, type FormEvent } from 'react'

import { Mascot } from '@/components/brand/Mascot'
import { askAnswer, suggestions, type AskAnswer } from '@/lib/ask'
import { useCurrentResult } from '@/lib/current-result'
import { Kw } from '@/lib/highlight'
import { useRules } from '@/lib/rules'

type Msg = { id: number; who: 'me' | 'ta'; text?: string; answer?: AskAnswer; wait?: boolean }

export function AskPanel() {
  const { data } = useRules()
  const { current } = useCurrentResult()
  const [open, setOpen] = useState(false)
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [asked, setAsked] = useState(false)
  const [input, setInput] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const btnRef = useRef<HTMLButtonElement>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const nextId = useRef(1)
  const wasOpen = useRef(false)

  useEffect(() => {
    if (open) {
      if (!msgs.length)
        setMsgs([
          {
            id: nextId.current++,
            who: 'ta',
            text: 'Bạn hỏi gì về các quy định TrustAgent đang kiểm cũng được, mình trả lời kèm nguyên văn điều luật.',
          },
        ])
      inputRef.current?.focus()
    } else if (wasOpen.current) btnRef.current?.focus()
    wasOpen.current = open
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])
  useEffect(() => {
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight
  }, [msgs])

  const send = (q: string) => {
    q = q.trim()
    if (!q) return
    setAsked(true)
    setInput('')
    const waitId = nextId.current++
    setMsgs((m) => [...m, { id: nextId.current++, who: 'me', text: q }, { id: waitId, who: 'ta', wait: true, text: 'Đang tìm trong các quy định…' }])
    const answer: AskAnswer = data
      ? askAnswer(q, data.rules, data.areas, current)
      : { kind: 'none', text: 'Chưa tải được danh sách quy định. Tải lại trang rồi hỏi lại nhé.' }
    setTimeout(() => setMsgs((m) => m.map((x) => (x.id === waitId ? { id: waitId, who: 'ta', answer } : x))), 350)
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    send(input)
  }

  return (
    <>
      <button
        ref={btnRef}
        className={`ask${open ? ' open' : ''}`}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls="askP"
        onClick={() => setOpen((v) => !v)}
      >
        <Mascot />
        <span>Hỏi TrustAgent</span>
      </button>
      <section
        className="askp"
        id="askP"
        role="dialog"
        aria-labelledby="askH"
        hidden={!open}
        onKeyDown={(e) => {
          if (e.key === 'Escape') {
            e.stopPropagation()
            setOpen(false)
          }
        }}
      >
        <header>
          <Mascot />
          <div>
            <h2 id="askH">Hỏi TrustAgent</h2>
            <p>
              {data ? `Về ${data.rules.length} quy định đang kiểm và kết quả bạn vừa xem` : 'Về các quy định đang kiểm'}
            </p>
          </div>
          <button className="askclose" type="button" aria-label="Đóng" onClick={() => setOpen(false)}>
            <svg viewBox="0 0 18 18" aria-hidden="true">
              <path d="M4 4l10 10M14 4L4 14" />
            </svg>
          </button>
        </header>
        <div className="msgs" ref={listRef} aria-live="polite">
          {msgs.map((m) => (
            <div key={m.id} className={`msg ${m.who}${m.wait ? ' wait' : ''}`}>
              {m.answer ? <Answer a={m.answer} /> : m.text}
            </div>
          ))}
        </div>
        {!asked && (
          <div className="sugg">
            {suggestions(current).map((q) => (
              <button key={q} type="button" className="chip" onClick={() => send(q)}>
                {q}
              </button>
            ))}
          </div>
        )}
        <form className="askf" onSubmit={submit}>
          <label className="sr" htmlFor="askI">
            Câu hỏi của bạn
          </label>
          <input
            ref={inputRef}
            id="askI"
            autoComplete="off"
            maxLength={300}
            placeholder="Hỏi về một quy định"
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button className="btn main" type="submit">
            Gửi
          </button>
        </form>
        <p className="fine">Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý.</p>
      </section>
    </>
  )
}

function Answer({ a }: { a: AskAnswer }) {
  if (a.kind === 'none') return <>{a.text}</>
  if (a.kind === 'rule')
    return (
      <>
        <b>{a.title}</b>
        <small>{a.citation}</small>
        <blockquote>
          “<Kw text={a.quote} />”
        </blockquote>
      </>
    )
  return (
    <>
      <b>{a.title}</b>
      {a.items.length > 0 && (
        <ul>
          {a.items.map((t, i) => (
            <li key={i}>
              <Kw text={t} />
            </li>
          ))}
        </ul>
      )}
      {a.note && <small>{a.note}</small>}
    </>
  )
}
