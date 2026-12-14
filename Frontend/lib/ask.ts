// "Hỏi TrustAgent": answers come from the rule list the server sent (GET /api/v1/rules) and from the result on
// screen, never from a model, so every answer about a rule carries its citation and the law's own words (DESIGN.md 10.5).
import type { Area, Rule } from '@/lib/api'

export interface ResultSummary {
  label: string
  violations: { title: string; detail: string }[]
  questions: string[]
}

export type AskAnswer =
  | { kind: 'rule'; title: string; citation: string; quote: string }
  | { kind: 'result'; title: string; items: string[]; note?: string }
  | { kind: 'none'; text: string }

const STOP = new Set(
  'thì là có của và cho được không những bao nhiêu gì nào khi phải trong với các một này đó lâu ai'.split(' '),
)
const QUOTE_MAX = 320

export function fallback(rules: Rule[], areas: Area[]): string {
  return `Mình chỉ trả lời về ${rules.length} quy định TrustAgent đang kiểm, trong các lĩnh vực: ${areas
    .map((a) => a.name.toLowerCase())
    .join(', ')}. Bạn thử hỏi cụ thể hơn nhé.`
}

export function askAnswer(question: string, rules: Rule[], areas: Area[], result: ResultSummary | null): AskAnswer {
  const l = question.toLowerCase()
  if (result && /vì sao|tại sao|kết quả|thiếu thông tin/.test(l)) {
    if (result.violations.length)
      return {
        kind: 'result',
        title: `Có ${result.violations.length} quy định bị vi phạm`,
        items: result.violations.map((v) => `${v.title}: ${v.detail}`),
        note: 'Mở từng mục trong phần Chỗ vi phạm để xem nguyên văn điều luật.',
      }
    if (result.questions.length)
      return { kind: 'result', title: `Còn ${result.questions.length} câu hỏi chưa trả lời`, items: result.questions }
    return {
      kind: 'result',
      title: result.label,
      items: [],
      note: 'Các quy định đã đối chiếu đều không thấy vi phạm với dữ kiện bạn đã xác nhận.',
    }
  }
  const words = l.split(/[^\p{L}\d%]+/u).filter((w) => w.length > 1 && !STOP.has(w))
  const hitAreas = areas.filter((a) => a.keywords.some((k) => l.includes(k))).map((a) => a.id)
  const scored = rules
    .map((r) => {
      const text = `${r.title} ${r.citation} ${r.quote}`.toLowerCase()
      let n = words.filter((w) => text.includes(w)).length
      if (hitAreas.includes(r.area)) n += 2
      if (/giờ|bao lâu/.test(l) && /giờ|ngày/.test(r.title)) n += 1
      return [n, r] as const
    })
    .filter(([n]) => n >= 2)
    .sort((a, b) => b[0] - a[0])
  if (!scored.length) return { kind: 'none', text: fallback(rules, areas) }
  const r = scored[0][1]
  const quote = r.quote.length > QUOTE_MAX ? r.quote.slice(0, QUOTE_MAX).replace(/\s\S*$/, '') + '…' : r.quote
  return { kind: 'rule', title: r.title, citation: r.citation, quote }
}

export function suggestions(result: { status: string } | null): string[] {
  const out: string[] = []
  if (result?.status === 'violation') out.push('Vì sao kết quả có vi phạm?')
  else if (result?.status === 'needs_review' || result?.status === 'needs_confirmation') out.push('Còn thiếu thông tin gì?')
  out.push('Lộ dữ liệu thì phải báo trong bao lâu?', 'Phạt hợp đồng tối đa bao nhiêu?', 'Trái phiếu riêng lẻ được bán cho ai?')
  return out.slice(0, 3)
}
