// Runs once when the Next.js server starts. In production, refuse to start rather than proxy API keys
// and user text to a missing or unencrypted backend address.
import { backendUrlProblem } from './lib/backend'

export function register() {
  if (process.env.NEXT_RUNTIME !== 'nodejs' || process.env.NODE_ENV !== 'production') return
  const problem = backendUrlProblem(process.env.BACKEND_URL)
  if (problem) {
    console.error(`TrustAgent UI not started: ${problem}.`)
    process.exit(1)
  }
}
