// The words the UI shows for a result. Run: node --experimental-strip-types scripts/check-labels.mjs
// A one-step result rests on facts nobody confirmed: its label and meaning must say so and never read as compliant.
import { STATUSES, STATUS_LABELS, STATUS_MEANING, formatValue, parseAmount } from '../lib/labels.ts'

const problems = []
const expect = (ok, message) => ok || problems.push(message)

for (const status of ['compliant', 'violation', 'needs_review', 'needs_confirmation', 'out_of_scope']) {
  expect(STATUSES.includes(status), `${status} missing from the history filter`)
  expect(STATUS_LABELS[status]?.trim(), `${status} has no label`)
  expect(STATUS_MEANING[status]?.trim(), `${status} has no meaning`)
}
const unconfirmed = `${STATUS_LABELS.needs_confirmation} ${STATUS_MEANING.needs_confirmation}`.toLowerCase()
expect(unconfirmed.includes('chưa được xác nhận'), 'needs_confirmation does not say the facts are unconfirmed')
expect(!STATUS_LABELS.needs_confirmation.toLowerCase().includes('tuân thủ'), 'needs_confirmation label says tuân thủ')
expect(STATUS_MEANING.needs_confirmation.includes('chưa phải kết luận tuân thủ'), 'needs_confirmation meaning is unclear')
expect(STATUS_MEANING.compliant.includes('đã xác nhận'), 'compliant does not say it rests on confirmed facts')

expect(formatValue(null) === 'Chưa rõ', 'null is not shown as unknown')
expect(formatValue(false) === 'Không', 'false is not shown as Không')
expect(formatValue(8.0004) === '8,0004', `a decimal is rounded when shown: ${formatValue(8.0004)}`)
expect(formatValue(500000000, 'Giá trị hợp đồng (đồng)') === '500.000.000 đồng', formatValue(500000000, 'Giá trị hợp đồng (đồng)'))

// Numbers are typed the way the UI shows them: a dot groups thousands, a comma marks decimals.
const amounts = [
  ['15.000', true, 15000],
  ['100.000.000', true, 100000000],
  ['2000', true, 2000],
  [' 1 500 ', true, 1500],
  ['12,000', true, null], // a comma is a decimal mark: not a whole number
  ['2,5', false, 2.5],
  ['1.234,5', false, 1234.5],
  ['2.5', true, null],
  ['-5', true, null],
  ['abc', true, null],
  ['9999999999999999999', true, null],
]
for (const [raw, integer, want] of amounts) {
  const got = parseAmount(raw, integer)
  expect(got === want, `parseAmount(${JSON.stringify(raw)}, ${integer}) = ${got}, want ${want}`)
}
expect(parseAmount('', true) === undefined, 'an empty box is not "no answer"')

if (problems.length) {
  console.error(problems.join('\n'))
  process.exit(1)
}
console.log('labels: ok')
