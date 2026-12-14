'use client'

import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'

import { Icon, Mascot } from '@/components/brand/Mascot'
import { DocumentView, type EvidenceOwner } from '@/components/check/DocumentView'
import { QuestionCard, initialAnswer, keyOf, mustSettle, type Answer } from '@/components/check/QuestionCard'
import { ResultView } from '@/components/check/ResultView'
import { byRule, questions, type CheckResult, type ConfirmedFact } from '@/components/check/result'
import { SAMPLES, SAMPLE_PARAM } from '@/components/check/samples'
import { ApiError, errorMessage, extractFacts, verifyFacts, type CheckOutcomeKind, type Extraction, type FactValue, type Verdict } from '@/lib/api'
import { STATUS_LABELS } from '@/lib/labels'
import { useCurrentResult } from '@/lib/current-result'
import { Tokens, redactPreview } from '@/lib/highlight'
import { remember, store } from '@/lib/history'
import { areaName, detectAreas, foundKeywords, rulesOf, useRules } from '@/lib/rules'

type Step = 'describe' | 'confirm' | 'checking' | 'result'
const HASH: Record<Step, string> = { describe: '', confirm: '#xac-nhan', checking: '#xac-nhan', result: '#ket-qua' }
const MAX_CHARS = 2000
const STEP_NO: Record<Step, number> = { describe: 1, confirm: 2, checking: 2, result: 3 }
const fmt = (n: number) => n.toLocaleString('vi-VN')

interface Problem {
  message: string
  action: 'read' | 'judge' | 'reread'
}

interface Checking {
  rules: { id: string; title: string }[]
  now: number
  outcomes: Record<string, CheckOutcomeKind> | null
  shown: number
}

export function CheckFlow() {
  const { data: rules } = useRules()
  const { setCurrent } = useCurrentResult()
  const [step, setStep] = useState<Step>('describe')
  const [text, setText] = useState('')
  const [busy, setBusy] = useState<'reading' | 'judging' | null>(null)
  const [problem, setProblem] = useState<Problem | null>(null)
  const [sheet, setSheet] = useState<Extraction | null>(null)
  const [readFor, setReadFor] = useState('')
  const [named, setNamed] = useState<string[]>([])
  const [answers, setAnswers] = useState<Record<string, Answer>>({})
  const [asked, setAsked] = useState<ReadonlySet<string>>(new Set())
  const [active, setActive] = useState<ReadonlySet<string>>(new Set())
  const [result, setResult] = useState<CheckResult | null>(null)
  const [checking, setChecking] = useState<Checking | null>(null)
  const [pickAreas, setPickAreas] = useState<string[]>([])
  const [sweep, setSweep] = useState(true)
  const h1 = useRef<HTMLHeadingElement>(null)
  const h2 = useRef<HTMLHeadingElement>(null)
  const h3 = useRef<HTMLHeadingElement>(null)
  const area = useRef<HTMLTextAreaElement>(null)
  const dock = useRef<HTMLDivElement>(null)
  const stepRef = useRef<Step>('describe')
  stepRef.current = step

  // -- the step lives in the URL, so the browser's back button moves between steps
  const go = useCallback((next: Step, push = true) => {
    setStep(next)
    if (push && typeof window !== 'undefined' && location.hash !== HASH[next])
      history.pushState(null, '', HASH[next] || location.pathname + location.search)
    requestAnimationFrame(() => {
      const target = next === 'describe' ? h1 : next === 'confirm' ? h2 : next === 'result' ? h3 : null
      target?.current?.focus({ preventScroll: true })
      scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
    })
  }, [])

  useEffect(() => {
    // Start on step 1 whatever the address says: a reload loses the sheet, so the later steps have nothing to show.
    const params = new URLSearchParams(location.search)
    const sample = SAMPLES.find((s) => s.id === params.get(SAMPLE_PARAM))
    if (sample) setText(sample.text)
    else setText(store.get('ta-draft') ?? '')
    if (location.hash || sample) history.replaceState(null, '', location.pathname)
  }, [])

  useEffect(() => {
    const onPop = () => {
      const hash = location.hash
      const want: Step = hash === '#ket-qua' ? 'result' : hash === '#xac-nhan' ? 'confirm' : 'describe'
      if (stepRef.current === 'checking') return
      if (want === 'result' && !result) return go('describe', false)
      if (want === 'confirm' && !sheet) return go('describe', false)
      setSweep(false)
      go(want, false)
    }
    addEventListener('popstate', onPop)
    return () => removeEventListener('popstate', onPop)
  }, [go, result, sheet])

  // -- the dock never covers the ask button: lift it while step 2 is open
  useEffect(() => {
    const root = document.documentElement
    if (step !== 'confirm' || !dock.current) {
      root.style.setProperty('--lift', '0px')
      return
    }
    const el = dock.current
    const set = () => root.style.setProperty('--lift', `${el.offsetHeight + 8}px`)
    set()
    const ro = new ResizeObserver(set)
    ro.observe(el)
    return () => {
      ro.disconnect()
      root.style.setProperty('--lift', '0px')
    }
  }, [step])

  const write = (value: string) => {
    setText(value)
    store.set('ta-draft', value)
  }

  // -- step 1 -> 2
  async function read(description: string, areas: string[], keep: Record<string, Answer>, keepAsked?: ReadonlySet<string>) {
    setProblem(null)
    setBusy('reading')
    const carry = description === readFor ? keep : {}
    try {
      const sheet = await extractFacts(description, areas)
      const next: Record<string, Answer> = {}
      for (const s of sheet.scenarios)
        for (const f of s.facts) {
          const key = keyOf(s.scenario, f.name)
          // Only what the person settled carries over, and only for the same description.
          next[key] = carry[key]?.decided ? carry[key] : initialAnswer(f)
        }
      setSheet(sheet)
      setReadFor(description)
      setNamed(areas)
      setAnswers(next)
      setAsked(keepAsked ?? new Set())
      if (sheet.scenarios.length === 0) {
        setPickAreas([])
        go('describe', false)
        return 'none' as const
      }
      setSweep(true)
      go('confirm')
      return 'ok' as const
    } catch (err) {
      setProblem({ message: errorMessage(err), action: 'read' })
      return 'failed' as const
    } finally {
      setBusy(null)
    }
  }

  const start = () => {
    const t = text.trim()
    if (t.length < 5 || busy) return
    setResult(null)
    read(t, [], {})
  }

  // -- step 2 -> checking -> 3
  const rows = useMemo(() => sheet?.scenarios.flatMap((s) => s.facts.map((f) => ({ s, f, key: keyOf(s.scenario, f.name) }))) ?? [], [sheet])
  const required = rows.filter(({ f, key }) => mustSettle(f, asked.has(key)))
  const open = rows.filter(({ f, key }) => (mustSettle(f, asked.has(key)) && !answers[key]?.decided) || answers[key]?.invalid)

  async function judge(sheetToUse = sheet, answersToUse = answers) {
    if (!sheetToUse || busy) return
    const facts: Record<string, Record<string, FactValue>> = {}
    const sent: ConfirmedFact[] = []
    for (const s of sheetToUse.scenarios) {
      facts[s.scenario] = {}
      for (const f of s.facts) {
        const key = keyOf(s.scenario, f.name)
        const a = answersToUse[key]
        // Every row the person settled, and every fact a rule uses (unsettled ones go as unknown).
        if (!a?.decided && !f.used_by_rules) continue
        const value = a?.decided ? a.value : null
        facts[s.scenario][f.name] = value
        sent.push({ key, label: f.label, value, machine: f.value, changed: !!a?.decided && value !== f.value && f.value !== null })
      }
    }
    const areas = sheetToUse.scenarios.map((s) => s.scenario)
    const list = rules ? rulesOf(rules.rules, areas).map((r) => ({ id: r.id, title: r.title })) : []
    setProblem(null)
    setBusy('judging')
    setChecking({ rules: list, now: 0, outcomes: null, shown: 0 })
    go('checking', false)
    let verdict: Verdict
    try {
      verdict = await verifyFacts(sheetToUse.extraction_id, facts)
    } catch (err) {
      setBusy(null)
      setChecking(null)
      const stale = err instanceof ApiError && (err.status === 404 || err.status === 409)
      setProblem(
        stale
          ? { message: 'Phiên xác nhận đã hết hạn. Đọc lại mô tả để tiếp tục.', action: 'reread' }
          : { message: errorMessage(err), action: 'judge' },
      )
      setSweep(false)
      go(sheetToUse.scenarios.length ? 'confirm' : 'describe', false)
      return
    }
    remember(verdict.audit_id)
    const outcomes = Object.fromEntries(verdict.checks.map((c) => [c.rule, c.outcome]))
    const done: CheckResult = {
      verdict,
      areas: areas.map((a) => areaName(rules, a)),
      facts: sent.filter((f) => f.value !== null || f.machine !== null || answersToUse[f.key]?.decided),
      text: sheetToUse.redacted_text,
      at: new Date(),
    }
    setCurrent({
      status: verdict.status,
      label: STATUS_LABELS[verdict.status],
      violations: byRule(verdict.violations).map((v) => ({ title: v.title, detail: v.details.join(' ') })),
      questions: questions(verdict.missing_facts),
    })
    // The server's own list of what it checked replaces the preview list.
    const checked = verdict.checks.map((c) => ({ id: c.rule, title: c.title }))
    setChecking((c) => (c ? { ...c, rules: checked, outcomes } : c))
    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
    const steps = reduced ? 0 : checked.length
    for (let i = 1; i <= steps; i++) {
      await new Promise((r) => setTimeout(r, 140))
      setChecking((c) => (c ? { ...c, shown: i } : c))
    }
    if (!reduced) await new Promise((r) => setTimeout(r, 350))
    setBusy(null)
    setResult(done)
    setChecking(null)
    if (stepRef.current === 'checking') go('result')
  }

  // While the server works, a spinner walks down the list; it waits on the last rule until the answer is in.
  useEffect(() => {
    if (!checking || checking.outcomes || checking.rules.length < 2) return
    const t = setInterval(() => setChecking((c) => (c && !c.outcomes && c.now < c.rules.length - 1 ? { ...c, now: c.now + 1 } : c)), 420)
    return () => clearInterval(t)
  }, [checking])

  // -- result -> back to the questions: the sheet is used up, so read the description again, keeping answers
  const fix = async () => {
    if (!result) return
    const v = result.verdict
    const ask = new Set(v.missing_facts.map((m) => keyOf(m.scenario || v.scenario, m.fact)))
    const outcome = await read(readFor, sheet ? sheet.scenarios.map((s) => s.scenario) : named, answers, ask)
    if (outcome === 'failed') setProblem((p) => p && { ...p, action: 'reread' })
  }

  const fresh = () => {
    write('')
    setSheet(null)
    setResult(null)
    setAnswers({})
    setAsked(new Set())
    setReadFor('')
    setNamed([])
    setProblem(null)
    setCurrent(null)
    go('describe')
    requestAnimationFrame(() => area.current?.focus())
  }

  const retry = () => {
    if (!problem) return
    if (problem.action === 'judge') judge()
    else if (problem.action === 'reread') read(readFor, sheet ? sheet.scenarios.map((s) => s.scenario) : named, answers, asked)
    else start()
  }

  const n = STEP_NO[step]
  const stepper = (
    <ol className="steps" aria-label="Các bước">
      {['Mô tả', 'Xác nhận', 'Kết quả'].map((label, i) => {
        const no = i + 1
        const back = no < n && !busy
        return (
          <li key={label} className={no === n ? 'on' : no < n ? 'ok' : undefined} aria-current={no === n ? 'step' : undefined}>
            {back ? (
              <button type="button" className="stepb" onClick={() => (no === 1 ? go('describe') : fix())}>
                <b>{no}</b>
                {label}
              </button>
            ) : (
              <>
                <b>{no}</b>
                {label}
              </>
            )}
          </li>
        )
      })}
    </ol>
  )

  const problemBox = problem && (
    <div className="err" role="alert">
      <p>{problem.message}</p>
      <button className="btn" type="button" onClick={retry} disabled={!!busy}>
        {problem.action === 'reread' ? 'Đọc lại mô tả' : 'Thử lại'}
      </button>
    </div>
  )

  return (
    <section aria-label="Kiểm tra">
      {stepper}
      {step === 'describe' && (
        <Describe
          text={text}
          onText={write}
          onStart={start}
          busy={busy === 'reading'}
          headingRef={h1}
          areaRef={area}
          problem={problemBox}
          none={!!sheet && sheet.scenarios.length === 0 && readFor === text.trim()}
          pick={pickAreas}
          onPick={setPickAreas}
          onReadWith={() => read(text.trim(), pickAreas, {})}
          onOutOfScope={() => judge()}
        />
      )}

      {step === 'confirm' && sheet && (
        <div className="step">
          <div className="rev">
            <div className="card paper">
              <h2>Mô tả của bạn</h2>
              <p className="sub">Phần tô vàng là chỗ máy dựa vào</p>
              <DocumentView
                text={sheet.redacted_text}
                owners={rows.filter(({ f, key }) => f.used_by_rules || asked.has(key)).map(({ f, key }): EvidenceOwner => ({ key, label: f.label, evidence: f.evidence }))}
                active={active}
                sweep={sweep}
                onActivate={(k) => setActive(k ?? new Set())}
                onPick={(key) => {
                  const card = document.querySelector<HTMLElement>(`.q[data-key="${CSS.escape(key)}"]`)
                  card?.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
                  card?.querySelector<HTMLElement>('[tabindex="0"],input,button')?.focus({ preventScroll: true })
                }}
              />
            </div>
            <div className="qs">
              <div className="qs-h">
                <div>
                  <h2 ref={h2} tabIndex={-1}>
                    Kiểm lại những gì máy đọc được
                  </h2>
                  <p className="sub">{sheet.scenarios.map((s) => areaName(rules, s.scenario)).join(', ')}</p>
                </div>
                <div className="key" aria-hidden="true">
                  <span>
                    <i className="guess" />
                    Máy đoán
                  </span>
                  <span>
                    <i className="kept" />
                    Bạn giữ
                  </span>
                  <span>
                    <i className="mine" />
                    Bạn sửa
                  </span>
                </div>
              </div>
              <div className="meter" aria-hidden="true">
                <i style={{ width: `${required.length ? ((required.length - open.filter((o) => required.includes(o)).length) / required.length) * 100 : 100}%` }} />
              </div>
              {problemBox}
              {sheet.scenarios.map((s) => {
                const first = (f: (typeof s.facts)[number]) => f.needs_answer || asked.has(keyOf(s.scenario, f.name))
                const shown = [...s.facts.filter(first), ...s.facts.filter((f) => f.used_by_rules && !first(f))]
                const rest = s.facts.filter((f) => !f.used_by_rules && !first(f))
                const card = (f: (typeof s.facts)[number]) => {
                  const key = keyOf(s.scenario, f.name)
                  return (
                    <QuestionCard
                      key={key}
                      row={f}
                      rowKey={key}
                      asked={asked.has(key)}
                      answer={answers[key]}
                      hot={active.has(key)}
                      onAnswer={(k, a) => setAnswers((prev) => ({ ...prev, [k]: a }))}
                      onActivate={(k) => setActive(k ?? new Set())}
                    />
                  )
                }
                return (
                  <section key={s.scenario} aria-label={areaName(rules, s.scenario)}>
                    {sheet.scenarios.length > 1 && <h3 className="grp">{areaName(rules, s.scenario)}</h3>}
                    <ol>{shown.map(card)}</ol>
                    {rest.length > 0 && (
                      <details className="more-f">
                        <summary>Xem {rest.length} dữ kiện khác, không ảnh hưởng kết quả</summary>
                        <ol>{rest.map(card)}</ol>
                      </details>
                    )}
                  </section>
                )
              })}
              {rules && (
                <AddArea
                  missing={rules.areas.filter((a) => !sheet.scenarios.some((s) => s.scenario === a.id))}
                  disabled={!!busy}
                  onAdd={async (id) => {
                    if ((await read(readFor, [...new Set([...sheet.scenarios.map((s) => s.scenario), id])], answers, asked)) === 'failed')
                      setProblem((p) => p && { ...p, action: 'reread' })
                  }}
                />
              )}
            </div>
          </div>
          <div className="dock" ref={dock}>
            <p id="left" className={open.length ? undefined : 'done'} aria-live="polite">
              {open.length ? `Còn ${open.length} dòng cần xác nhận` : 'Đủ để xem kết quả'}
            </p>
            <div className="btns">
              <button className="btn" type="button" onClick={() => go('describe')} disabled={!!busy}>
                Sửa mô tả
              </button>
              <button className="btn main" type="button" aria-describedby="left" disabled={open.length > 0 || !!busy} onClick={() => judge()}>
                {busy === 'reading' ? 'Đang đọc lại…' : 'Xem kết quả'}
              </button>
            </div>
          </div>
        </div>
      )}

      {step === 'checking' && checking && (
        <div className="step">
          <div className="card chk" role="status">
            <div className="chk-h">
              <Mascot pose={1} className="coc" />
              <h2>
                {checking.outcomes && checking.shown >= checking.rules.length
                  ? 'Đã đối chiếu xong'
                  : checking.rules.length
                    ? `Đang đối chiếu ${checking.rules.length} quy định`
                    : 'Đang đối chiếu'}
              </h2>
            </div>
            {checking.rules.length > 0 && (
              <ol>
                {checking.rules.map((r, i) => {
                  const kind = checking.outcomes && i < checking.shown ? checking.outcomes[r.id] : undefined
                  const now = !kind && (checking.outcomes ? i === checking.shown : i === checking.now)
                  return (
                    <li key={r.id} className={kind ? 'done' : now ? 'now' : undefined}>
                      <span className={`dot${kind ? ` ${OUTCOME_CLS[kind]}` : ''}`} aria-hidden="true">
                        {kind ? OUTCOME_GLYPH[kind] : ''}
                      </span>
                      <span>{r.title}</span>
                      {kind && <span className="sr">: {OUTCOME_WORD[kind]}</span>}
                    </li>
                  )
                })}
              </ol>
            )}
          </div>
        </div>
      )}

      {step === 'result' && result && (
        <>
          {problemBox}
          <ResultView result={result} headingRef={h3} onFix={fix} onNew={fresh} fixing={busy === 'reading'} />
        </>
      )}
    </section>
  )
}

const OUTCOME_CLS = { violated: 'v', satisfied: 'ok', undetermined: 'open', not_applicable: 'na' } as const
const OUTCOME_GLYPH = { violated: '✕', satisfied: '✓', undetermined: '?', not_applicable: '–' } as const
const OUTCOME_WORD = { violated: 'vi phạm', satisfied: 'đáp ứng', undetermined: 'thiếu thông tin', not_applicable: 'không áp dụng' } as const

function AddArea({ missing, disabled, onAdd }: { missing: { id: string; name: string }[]; disabled: boolean; onAdd: (id: string) => void }) {
  if (!missing.length) return null
  return (
    <details className="more-f">
      <summary>Mô tả còn thuộc lĩnh vực khác?</summary>
      <div className="areas">
        {missing.map((a) => (
          <button key={a.id} type="button" className="chip" disabled={disabled} onClick={() => onAdd(a.id)}>
            Đọc thêm: {a.name}
          </button>
        ))}
      </div>
    </details>
  )
}

interface DescribeProps {
  text: string
  onText: (t: string) => void
  onStart: () => void
  busy: boolean
  headingRef: React.RefObject<HTMLHeadingElement>
  areaRef: React.RefObject<HTMLTextAreaElement>
  problem: React.ReactNode
  none: boolean
  pick: string[]
  onPick: (ids: string[]) => void
  onReadWith: () => void
  onOutOfScope: () => void
}

function Describe({ text, onText, onStart, busy, headingRef, areaRef, problem, none, pick, onPick, onReadWith, onOutOfScope }: DescribeProps) {
  const { data, failed, retry } = useRules()
  // The live panel follows the text 250 ms after typing stops (DESIGN.md 7.1).
  const [seen, setSeen] = useState(text)
  useEffect(() => {
    const t = setTimeout(() => setSeen(text), 250)
    return () => clearTimeout(t)
  }, [text])
  const has = seen.trim().length > 0
  const hit = data ? detectAreas(data.areas, seen) : []
  const kws = data ? foundKeywords(data.areas, seen) : []
  const redacted = redactPreview(seen)
  const nRules = data ? rulesOf(data.rules, hit).length : 0
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault()
      onStart()
    }
  }
  return (
    <div className="step s1">
      <div>
        <h1 ref={headingRef} tabIndex={-1}>
          Kiểm tra một nghiệp vụ
        </h1>
        <p className="lede">
          {data
            ? `Mô tả việc doanh nghiệp đang làm. TrustAgent đối chiếu với ${data.rules.length} quy định trong ${data.areas.length} lĩnh vực và chỉ ra điều khoản bị vi phạm.`
            : 'Mô tả việc doanh nghiệp đang làm. TrustAgent đối chiếu với các quy định đang kiểm và chỉ ra điều khoản bị vi phạm.'}
        </p>
        <div className="pad">
          <label htmlFor="desc" className="sr">
            Mô tả việc cần kiểm tra
          </label>
          <textarea
            id="desc"
            ref={areaRef}
            maxLength={MAX_CHARS}
            value={text}
            disabled={busy}
            aria-describedby="cnt"
            placeholder="Mô tả việc doanh nghiệp đang làm: làm gì, với dữ liệu hay khoản tiền nào, đã có biện pháp gì."
            onChange={(e) => onText(e.target.value)}
            onKeyDown={onKey}
          />
          <div className="pad-foot">
            <small id="cnt" className={`num-t${text.length > 1800 ? ' cnt-warn' : ''}`}>
              {fmt(text.length)}/{fmt(MAX_CHARS)}
            </small>
            <button className="btn main go" type="button" aria-keyshortcuts="Control+Enter" disabled={text.trim().length < 5 || busy} onClick={onStart}>
              {busy ? 'Đang đọc mô tả…' : 'Kiểm tra'}
              {!busy && <kbd aria-hidden="true">Ctrl Enter</kbd>}
            </button>
          </div>
        </div>
        <p className="sr" aria-live="polite">
          {busy ? 'Đang đọc mô tả' : ''}
        </p>
        {problem}
        {none && !busy && (
          <div className="pick">
            <p>
              <b>Máy chưa nhận ra lĩnh vực nào trong mô tả này.</b> Nếu mô tả thuộc một lĩnh vực bên dưới, chọn rồi đọc lại.
            </p>
            {data && (
              <div className="areas" role="group" aria-label="Chọn lĩnh vực">
                {data.areas.map((a) => (
                  <button
                    key={a.id}
                    type="button"
                    className="ar"
                    aria-pressed={pick.includes(a.id)}
                    onClick={() => onPick(pick.includes(a.id) ? pick.filter((x) => x !== a.id) : [...pick, a.id])}
                  >
                    {a.name}
                  </button>
                ))}
              </div>
            )}
            <div className="btns">
              <button className="btn main" type="button" disabled={!pick.length} onClick={onReadWith}>
                Đọc lại với lĩnh vực đã chọn
              </button>
              <button className="btn" type="button" onClick={onOutOfScope}>
                Vẫn xem kết quả
              </button>
            </div>
          </div>
        )}
        <div className="ex">
          <span>Thử ví dụ</span>
          {SAMPLES.map((s) => (
            <button key={s.id} type="button" className="chip" aria-pressed={text === s.text} disabled={busy} onClick={() => onText(s.text)}>
              {s.tag}
            </button>
          ))}
        </div>
        <ul className="trust">
          <li>
            <Icon name="lock" />
            Thông tin cá nhân được che trước khi lưu
          </li>
          <li>
            <Icon name="user" />
            Bạn xác nhận từng dữ kiện trước khi có kết luận
          </li>
          <li>
            <Icon name="quote" />
            Mỗi kết luận kèm trích dẫn nguyên văn điều luật
          </li>
        </ul>
      </div>
      <aside className={`card live${has ? ' on' : ''}`} aria-label="TrustAgent đang đọc">
        <h2>
          <span className="pulse" />
          <span>{has ? (hit.length ? 'Đang đọc mô tả' : 'Chưa nhận ra lĩnh vực nào') : 'Gõ mô tả để bắt đầu'}</span>
        </h2>
        <h3>Lĩnh vực nhận ra</h3>
        {failed ? (
          <p className="err-inline">
            Chưa tải được danh sách lĩnh vực.{' '}
            <button type="button" className="linkb" onClick={retry}>
              Tải lại
            </button>
          </p>
        ) : (
          <div className="areas">
            {(data?.areas ?? []).map((a) => (
              <span key={a.id} className={`ar${hit.includes(a.id) ? ' hit' : ''}`}>
                {a.name}
              </span>
            ))}
          </div>
        )}
        <div className="figs">
          <div className="fig">
            <b className="num-t">{fmt(nRules)}</b>
            <span>quy định sẽ đối chiếu</span>
          </div>
          <div className="fig">
            <b className="num-t">{fmt(redacted.count)}</b>
            <span>thông tin cá nhân sẽ che</span>
          </div>
        </div>
        {kws.length > 0 && (
          <div>
            <h3>Từ khóa bắt được</h3>
            <div className="kws">
              {kws.map((k) => (
                <span key={k}>{k}</span>
              ))}
            </div>
          </div>
        )}
        <details className="redact">
          <summary>Xem bản sẽ được lưu</summary>
          <p>{has ? <Tokens text={redacted.text} /> : <span className="dimt">Chưa có nội dung</span>}</p>
        </details>
      </aside>
    </div>
  )
}
