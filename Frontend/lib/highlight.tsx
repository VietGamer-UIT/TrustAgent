// Key terms (amounts, time limits, percentages, legal words) get a highlighter, as in DESIGN.md 10.3.
// The result is React nodes, never HTML strings, so text from the server or the person is always escaped.
import { Fragment, type ReactNode } from 'react'

const KW =
  /(\d{1,3}(?:\.\d{3})+(?:,\d+)?(?:\s(?:tỷ|triệu))?\s?(?:đồng|VNĐ|người|chủ thể dữ liệu)?|\d+(?:,\d+)?\s?(?:%|ngày làm việc|ngày|giờ|năm|tỷ đồng|triệu đồng|triệu VNĐ)|dữ liệu cá nhân nhạy cảm|dữ liệu cốt lõi|dữ liệu quan trọng|vân tay|sinh trắc|hồ sơ sức khỏe|chưa (?:được )?kiểm toán|chưa phân quyền|chưa có phân quyền|không (?:được )?mã hóa|mã hóa đã bị xóa|nước ngoài|xuyên biên giới|an ninh quốc gia|nhà đầu tư chứng khoán chuyên nghiệp|không quá|tối thiểu|chậm nhất)/g

/** The text with its key terms wrapped in <mark class="kw">. */
export function Kw({ text }: { text: string }): ReactNode {
  const parts = text.split(KW)
  return parts.map((part, i) =>
    i % 2 ? (
      <mark className="kw" key={i}>
        {part}
      </mark>
    ) : (
      <Fragment key={i}>{part}</Fragment>
    ),
  )
}

// A simplified port of Backend/forensics/privacy.py for the live preview only; the server redacts for real.
const PII: [RegExp, string][] = [
  [/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g, '[EMAIL]'],
  [/((?:STK|TK|số tài khoản|tài khoản)\s*(?:số\s*)?:?\s*)\d(?:[\s.-]?\d){7,29}(?!\d)/gi, '$1[ACCOUNT]'],
  [/(?<!\d)0\d{2}(?:[\s.-]?\d){9}(?!\d)/g, '[ID]'],
  [/(?<!\d)(?:\+84\s?|0)[35789](?:[\s.-]?\d){8}(?!\d)/g, '[PHONE]'],
  [/(?<!\p{L})((?:[Ôô]ng|[Bb]à|[Aa]nh|[Cc]hị|[Kk]hách hàng)\s+)(\p{Lu}\p{Ll}*(?:\s+\p{Lu}\p{Ll}*){0,3})/gu, '$1[NAME]'],
]

/** The text as it would be stored, and how many pieces were hidden. */
export function redactPreview(text: string): { text: string; count: number } {
  let count = 0
  let out = text
  for (const [re, token] of PII) {
    out = out.replace(re, (...m: string[]) => {
      count++
      return token.startsWith('$1') ? `${m[1]}${token.slice(2)}` : token
    })
  }
  return { text: out, count }
}

/** Placeholders like [PHONE] shown as small grey tags. */
export function Tokens({ text }: { text: string }): ReactNode {
  const parts = text.split(/(\[(?:EMAIL|ACCOUNT|ID|PHONE|NAME)\])/)
  return parts.map((part, i) =>
    i % 2 ? (
      <span className="tok" key={i}>
        {part}
      </span>
    ) : (
      <Fragment key={i}>{part}</Fragment>
    ),
  )
}

const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** Whether a keyword appears as a whole word or phrase (so "mst" does not match inside another word). */
export function hasWord(lower: string, keyword: string): boolean {
  return new RegExp(`(?<![\\p{L}\\d])${esc(keyword)}(?![\\p{L}\\d])`, 'u').test(lower)
}
