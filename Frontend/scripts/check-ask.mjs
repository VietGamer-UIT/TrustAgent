// "Hỏi TrustAgent" answers from the rule list alone. Run: node --experimental-strip-types scripts/check-ask.mjs <rules.json>
// rules.json is GET /api/v1/rules (scripts/verify.py writes it from the backend). Every rule answer must carry the
// citation and the law's own words; a question about something else must get the fallback, never a guess.
import { readFileSync } from 'node:fs'

import { askAnswer, suggestions } from '../lib/ask.ts'

const file = process.argv[2]
if (!file) {
  console.error('usage: check-ask.mjs <rules.json>')
  process.exit(2)
}
const { areas, rules } = JSON.parse(readFileSync(file, 'utf8'))
const problems = []
const expect = (ok, message) => ok || problems.push(message)

const asked = [
  ...suggestions(null),
  'Lộ dữ liệu khách hàng thì báo cơ quan chức năng trong mấy giờ?',
  'Chuyển dữ liệu cá nhân ra nước ngoài cần hồ sơ gì?',
  'Chậm nộp thuế thì sao?',
  'Phạt vi phạm hợp đồng tối đa bao nhiêu phần trăm?',
]
for (const q of asked) {
  const a = askAnswer(q, rules, areas, null)
  expect(a.kind === 'rule', `"${q}" gets no rule`)
  if (a.kind !== 'rule') continue
  const rule = rules.find((r) => r.title === a.title)
  expect(rule, `"${q}" names a rule that does not exist: ${a.title}`)
  expect(a.citation && a.citation === rule?.citation, `"${q}" has no citation`)
  expect(a.quote && rule?.quote.startsWith(a.quote.replace(/…$/, '')), `"${q}" quote is not the law's own words`)
}
expect(askAnswer('Phạt hợp đồng tối đa bao nhiêu?', rules, areas, null).citation?.includes('Điều 301'), 'the penalty cap is not Điều 301')
for (const q of ['Hôm nay trời có mưa không?', 'Giá vàng bao nhiêu?', 'Viết giúp tôi một bài thơ']) {
  expect(askAnswer(q, rules, areas, null).kind === 'none', `"${q}" is answered instead of the fallback`)
}
const result = { label: 'Có vi phạm', violations: [{ title: 'A', detail: 'B' }], questions: [] }
expect(askAnswer('Vì sao kết quả có vi phạm?', rules, areas, result).kind === 'result', 'the result on screen is not explained')
expect(suggestions({ status: 'violation' })[0].startsWith('Vì sao'), 'no result question after a violation')

if (problems.length) {
  console.error(problems.map((p) => `FAIL ${p}`).join('\n'))
  process.exit(1)
}
console.log('ask: ok')
