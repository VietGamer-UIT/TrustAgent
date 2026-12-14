'use client'

import { useRouter } from 'next/navigation'
import { useEffect, useMemo, useRef, useState } from 'react'

import { Icon } from '@/components/brand/Mascot'
import { SAMPLE_FOR_RULE, SAMPLE_PARAM } from '@/components/check/samples'
import { Kw } from '@/lib/highlight'
import { setQuery, useSlashFocus } from '@/lib/hooks'
import { areaName, useRules } from '@/lib/rules'

export function RuleLibrary() {
  const { data, failed, retry } = useRules()
  const router = useRouter()
  const [area, setArea] = useState('all')
  const [q, setQ] = useState('')
  const [ready, setReady] = useState(false)
  const search = useRef<HTMLInputElement>(null)
  useSlashFocus(search)

  useEffect(() => {
    const p = new URLSearchParams(location.search)
    setArea(p.get('lv') ?? 'all')
    setQ(p.get('q') ?? '')
    setReady(true)
  }, [])
  useEffect(() => {
    if (ready) setQuery({ lv: area === 'all' ? '' : area, q: q.trim() })
  }, [ready, area, q])

  const rules = data?.rules ?? []
  const areas = data?.areas ?? []
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return rules.filter(
      (r) =>
        (area === 'all' || r.area === area) &&
        (!needle || `${r.title} ${r.citation} ${r.quote} ${areaName(data, r.area)}`.toLowerCase().includes(needle)),
    )
  }, [rules, area, q, data])

  return (
    <section aria-labelledby="ruleH">
      <div className="pageh">
        <div>
          <h1 id="ruleH" tabIndex={-1}>
            Quy định đang kiểm
          </h1>
          <p>
            {data
              ? `${rules.length} quy định trong ${areas.length} lĩnh vực, trích nguyên văn từ văn bản luật`
              : 'Các quy định TrustAgent đối chiếu, trích nguyên văn từ văn bản luật'}
          </p>
        </div>
        <label className="search">
          <Icon name="search" />
          <span className="sr">Tìm quy định</span>
          <input
            ref={search}
            type="search"
            placeholder="Tìm theo tên, điều khoản hoặc nội dung"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </label>
      </div>
      {failed ? (
        <div className="card empty" role="alert">
          <p>Không kết nối được máy chủ. Thử lại sau ít phút.</p>
          <button className="btn" type="button" onClick={retry}>
            Thử lại
          </button>
        </div>
      ) : !data ? (
        <p className="empty" role="status">
          Đang tải quy định…
        </p>
      ) : (
        <div className="lib">
          <nav aria-label="Lĩnh vực">
            {[{ id: 'all', name: 'Tất cả lĩnh vực' }, ...areas].map((a) => (
              <button key={a.id} type="button" aria-pressed={area === a.id} onClick={() => setArea(a.id)}>
                <span>{a.name}</span>
                <em>{a.id === 'all' ? rules.length : rules.filter((r) => r.area === a.id).length}</em>
              </button>
            ))}
          </nav>
          <div aria-live="polite">
            {shown.length ? (
              <>
                <p className="libh">{shown.length} quy định</p>
                {shown.map((r) => (
                  <article key={r.id} className="card rule">
                    <h3>{r.title}</h3>
                    <p className="src">{r.citation}</p>
                    <blockquote>
                      <Kw text={r.quote} />
                    </blockquote>
                    <div className="row">
                      {r.threshold && <span className="lim">{r.threshold}</span>}
                      {SAMPLE_FOR_RULE[r.id] && (
                        <button className="try" type="button" onClick={() => router.push(`/?${SAMPLE_PARAM}=${SAMPLE_FOR_RULE[r.id]}`)}>
                          Thử với một ví dụ
                        </button>
                      )}
                    </div>
                  </article>
                ))}
              </>
            ) : (
              <p className="libh">Không tìm thấy quy định nào. Thử từ khóa khác, ví dụ &quot;trái phiếu&quot; hoặc &quot;Điều 301&quot;.</p>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
