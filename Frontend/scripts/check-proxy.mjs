// What the UI's API proxy forwards. Run: node --experimental-strip-types scripts/check-proxy.mjs
// The log list is reachable only by the browser's own ids (DESIGN.md 14.4), and one address cannot use up the API key.
import { clientAddress, forwardedQuery, overLimit } from '../lib/proxy-rules.ts'

const problems = []
const expect = (ok, message) => ok || problems.push(message)
const q = (path, search) => forwardedQuery(path, new URLSearchParams(search))
const id = (n) => `${String(n).padStart(8, '0')}-1111-4111-8111-111111111111`

expect(q('forensics/audit', '') === null, 'the log list without ids is forwarded')
expect(q('forensics/audit', 'limit=5') === null, 'the log list with only a limit is forwarded')
expect(q('forensics/audit', `ids=${id(1)}&offset=2`) === null, 'an unknown parameter is forwarded')
expect(q('forensics/audit', `ids=${id(1)}&scenario_type=x`) === null, 'a filter parameter is forwarded')
expect(q('forensics/audit', 'ids=abc') === null, 'an id that is not a UUID is forwarded')
expect(q('forensics/audit', `ids=${id(1)}&limit=-1`) === null, 'a negative limit is forwarded')
const hundred = Array.from({ length: 100 }, (_, i) => id(i)).join(',')
expect(q('forensics/audit', `ids=${hundred},${id(100)}`) === null, 'more than 100 ids are forwarded')
expect(q('forensics/audit', `ids=${hundred}&limit=100`)?.startsWith('?ids='), '100 ids are refused')
expect(q('forensics/audit', `ids=${id(1)},${id(2)}&limit=100`) === `?ids=${id(1)}%2C${id(2)}&limit=100`, 'two ids are rewritten')
expect(q('rules', '') === '', 'the rule list is refused')
expect(q('rules', 'x=1') === null, 'a parameter on the rule list is forwarded')
expect(q(`forensics/audit/${id(1)}`, 'ids=x') === null, 'a parameter on one record is forwarded')

const h = (pairs) => new Headers(pairs)
expect(clientAddress(h({ 'x-forwarded-for': '6.6.6.6, 10.0.0.1' })) === '10.0.0.1', 'the forgeable first address is used')
expect(clientAddress(h({ 'x-real-ip': '7.7.7.7' })) === '7.7.7.7', 'x-real-ip is ignored')
expect(clientAddress(h({})) === 'local', 'no address is not one bucket')

const t = 1_000_000
let allowed = 0
for (let i = 0; i < 25; i++) if (!overLimit('a', t + i, 20)) allowed++
expect(allowed === 20, `${allowed} writes a minute allowed, expected 20`)
expect(!overLimit('b', t + 30, 20), 'one address limits another')
expect(!overLimit('a', t + 60_001, 20), 'the limit does not reset after a minute')

if (problems.length) {
  console.error(problems.map((p) => `FAIL ${p}`).join('\n'))
  process.exit(1)
}
console.log('proxy: ok')
