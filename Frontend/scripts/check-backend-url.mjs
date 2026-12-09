// Cases for lib/backend.ts. Run: node --experimental-strip-types scripts/check-backend-url.mjs
import { backendUrlProblem } from '../lib/backend.ts'

const accepted = [
  'https://api.example.com',
  'https://api.example.com/some/path',
  'http://localhost:8000',
  'HTTP://LOCALHOST:8000',
  'http://127.0.0.1:8000',
  'http://[::1]:8000',
  'http://backend:8000',
]
const refused = [
  undefined,
  '',
  'not a url',
  'http://api.example.com',
  'http://evil.com.',
  'http://localhost.evil.com',
  'http://localhost@evil.com',
  'http://[2001:4860:4860::8888]',
  'http://[::ffff:8.8.8.8]',
  'http://134744072',
  'http://wpad',
  'http://com',
  'http://bücher',
  'http://0x08080808',
  'ftp://api.example.com',
]
const wrong = [
  ...accepted.filter((u) => backendUrlProblem(u) !== null).map((u) => `refused ${u}`),
  ...refused.filter((u) => backendUrlProblem(u) === null).map((u) => `accepted ${u}`),
]
if (wrong.length) {
  console.error(wrong.join('\n'))
  process.exit(1)
}
console.log(`backend URL rule: ${accepted.length + refused.length} cases ok`)
