'use client'

import { useState, type RefObject } from 'react'

import { Icon, Mascot } from '@/components/brand/Mascot'
import { byRule, countLine, questions, resultBlocks, resultLines, type CheckResult } from '@/components/check/result'
import { useToast } from '@/components/ui/Toast'
import { OUTCOME, STATUS_LABELS, STATUS_POSE, STATUS_TONE, formatValue } from '@/lib/labels'
import { pdfDoc } from '@/lib/export/pdf'
import { FEEDBACK_PATH } from '@/lib/feedback'
import { useFeedback } from '@/lib/feedback-context'
import { saveFile, stamp, textFile } from '@/lib/export/save'
import { Kw, Tokens } from '@/lib/highlight'

const MARK = {
  v: <path d="M4.5 4.5l7 7M11.5 4.5l-7 7" />,
  ok: <path d="M3.5 8.5l3 3 6-7" />,
  open: <path d="M6 6a2 2 0 1 1 2.8 1.8c-.5.3-.8.7-.8 1.2v.5M8 12.2v.1" />,
  na: <path d="M4.5 8h7" />,
}

export function OutcomeTag({ kind }: { kind: keyof typeof OUTCOME }) {
  const o = OUTCOME[kind]
  return (
    <span className={`res ${o.cls}`}>
      <svg viewBox="0 0 16 16" aria-hidden="true">
        {MARK[o.cls]}
      </svg>
      {o.label}
    </span>
  )
}

interface Props {
  result: CheckResult
  headingRef: RefObject<HTMLHeadingElement>
  onFix: () => void
  onNew: () => void
  fixing: boolean
}

export function ResultView({ result, headingRef, onFix, onNew, fixing }: Props) {
  const feedback = useFeedback()
  const toast = useToast()
  const [making, setMaking] = useState(false)
  const v = result.verdict
  const vs = byRule(v.violations)
  const qs = questions(v.missing_facts)
  const changed = result.facts.filter((f) => f.changed)
  const file = `ket-qua-trustagent-${stamp(result.at).file}`
  const reduced = typeof window !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches

  const copy = () => {
    const text = resultLines(result).join('\n')
    ;(navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject(new Error('no clipboard'))).then(
      () => toast('Đã sao chép kết quả'),
      () => toast('Trình duyệt chặn sao chép'),
    )
  }
  const pdf = async () => {
    setMaking(true)
    try {
      saveFile(`${file}.pdf`, await pdfDoc('Kết quả kiểm tra', resultBlocks(result)), 'application/pdf')
      toast('Đã tải file PDF')
    } catch {
      toast('Chưa tạo được file PDF')
    } finally {
      setMaking(false)
    }
  }
  const txt = () => {
    saveFile(`${file}.txt`, textFile(resultLines(result)), 'text/plain;charset=utf-8')
    toast('Đã tải file văn bản')
  }

  return (
    <div className="step s3">
      <div>
        <div className={`head ${STATUS_TONE[v.status]}`}>
          <Mascot pose={STATUS_POSE[v.status]} className={`coc${reduced ? '' : ' stamp'}`} />
          <div className="ht">
            <h1 ref={headingRef} tabIndex={-1}>
              {STATUS_LABELS[v.status]}
            </h1>
            <p>{countLine(v)}</p>
          </div>
        </div>

        {vs.length > 0 && (
          <div className="blk">
            <h2>Chỗ vi phạm</h2>
            <ul className="vio">
              {vs.map((x) => (
                <li key={x.rule}>
                  <b>{x.title}</b>
                  {x.details.map((d) => (
                    <p key={d}>
                      <Kw text={d} />
                    </p>
                  ))}
                  <details className="law" open>
                    <summary>{x.legal_reference}</summary>
                    <blockquote>
                      <Kw text={x.quote} />
                    </blockquote>
                  </details>
                </li>
              ))}
            </ul>
          </div>
        )}

        {qs.length > 0 && (
          <div className="blk">
            <h2>Cần bạn trả lời</h2>
            <ul className="open-q">
              {qs.map((q) => (
                <li key={q}>{q}</li>
              ))}
            </ul>
            <div className="btns-l">
              <button className="btn main" type="button" onClick={onFix} disabled={fixing}>
                {fixing ? 'Đang mở câu hỏi…' : 'Trả lời câu hỏi'}
              </button>
            </div>
          </div>
        )}

        {changed.length > 0 && (
          <div className="blk">
            <h2>Dữ kiện bạn đã sửa</h2>
            <div className="chg">
              {changed.map((f) => (
                <p key={f.key}>
                  {f.label}: <s>{formatValue(f.machine, f.label)}</s> <b>{formatValue(f.value, f.label)}</b>
                </p>
              ))}
            </div>
          </div>
        )}

        {v.checks.length > 0 && (
          <details className="fold">
            <summary>Các quy định đã đối chiếu ({v.checks.length})</summary>
            <ul>
              {v.checks.map((c) => (
                <li key={c.rule}>
                  <span className="rt">{c.title}</span>
                  <OutcomeTag kind={c.outcome} />
                </li>
              ))}
            </ul>
          </details>
        )}
        {result.facts.length > 0 && (
          <details className="fold">
            <summary>Dữ kiện kết quả dựa vào ({result.facts.length})</summary>
            <ul>
              {result.facts.map((f) => (
                <li key={f.key}>
                  <span className="rt">{f.label}</span>
                  <em className={`bl${f.changed || f.machine === null ? ' by-you' : ''}`}>{formatValue(f.value, f.label)}</em>
                </li>
              ))}
            </ul>
          </details>
        )}
        <details className="fold">
          <summary>Mô tả đã che thông tin cá nhân</summary>
          <p className="txt">
            <Tokens text={result.text} />
          </p>
        </details>
      </div>

      <aside className="card side" aria-label="Thao tác với kết quả">
        <dl>
          <div>
            <dt>Lĩnh vực</dt>
            <dd>{result.areas.join(', ') || 'Ngoài phạm vi'}</dd>
          </div>
          <div>
            <dt>Thời gian</dt>
            <dd className="num-t">{stamp(result.at).text}</dd>
          </div>
        </dl>
        <button className="btn main" type="button" onClick={onNew}>
          Kiểm tra việc khác
        </button>
        {qs.length === 0 && v.status !== 'out_of_scope' && (
          <button className="btn" type="button" onClick={onFix} disabled={fixing}>
            {fixing ? 'Đang mở dữ kiện…' : 'Sửa dữ kiện'}
          </button>
        )}
        <button className="btn" type="button" onClick={copy}>
          <Icon name="copy" />
          Sao chép kết quả
        </button>
        <button className="btn" type="button" onClick={pdf} disabled={making}>
          <Icon name="down" />
          {making ? 'Đang tạo file PDF…' : 'Tải file PDF'}
        </button>
        <button className="btn" type="button" onClick={txt}>
          <Icon name="down" />
          Tải file văn bản
        </button>
        {feedback && (
          <a className="btn" href={FEEDBACK_PATH} target="_blank" rel="noopener noreferrer">
            Góp ý cho TrustAgent
          </a>
        )}
        <p className="fine">
          Kết quả dựa trên những gì bạn đã xác nhận và các quy định TrustAgent đang kiểm. Với việc quan trọng, hãy hỏi thêm
          luật sư.
        </p>
      </aside>
    </div>
  )
}
