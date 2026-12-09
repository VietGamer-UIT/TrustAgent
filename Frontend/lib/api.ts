// TrustAgent API client. The browser only talks to its own origin; the
// Next.js server forwards /api/v1/* to the backend.

export type AuditStatus = 'compliant' | 'violation' | 'needs_review' | 'needs_confirmation' | 'out_of_scope'

export interface Violation {
  rule: string
  title: string
  detail: string
  legal_reference: string
}

export interface MissingFact {
  fact: string
  question: string
}

export interface AuditResult {
  audit_id: string
  scenario: string
  status: AuditStatus
  is_compliant: boolean
  violations: Violation[]
  missing_facts: MissingFact[]
  explanation: string
  extraction_mode: 'keyword' | 'llm'
  confidence: number
  duration_ms: number
}

export interface AuditRecord {
  id: string
  created_at: string
  user_input: string
  scenario_type: string
  status: AuditStatus
  violations: Violation[]
  missing_facts: MissingFact[]
  explanation: string
  extraction_mode: string
  confidence: number
  duration_ms: number
}

export interface AuditListResponse {
  items: AuditRecord[]
  total: number
  limit: number
  offset: number
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

function detailMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((d: { msg?: string }) => d.msg ?? JSON.stringify(d)).join('; ')
  }
  return `Máy chủ trả về lỗi ${status}.`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch {
    throw new ApiError('Không kết nối được tới máy chủ. Vui lòng thử lại.', 0)
  }
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(detailMessage(body, res.status), res.status)
  return body as T
}

export function extractErrorMessage(err: unknown): string {
  if (err instanceof Error) return err.message
  if (typeof err === 'string') return err
  return 'Lỗi không xác định'
}

/** Check one description against the legal rules and record it in the audit log. */
export function forensicsVerify(userInput: string): Promise<AuditResult> {
  return request('/api/v1/forensics/verify', {
    method: 'POST',
    body: JSON.stringify({ user_input: userInput }),
  })
}

/** List recent audit log entries. */
export function forensicsListAudits(params: {
  limit?: number
  offset?: number
  scenario_type?: string
  status?: AuditStatus
} = {}): Promise<AuditListResponse> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) query.set(key, String(value))
  }
  const qs = query.toString()
  return request(`/api/v1/forensics/audit${qs ? `?${qs}` : ''}`)
}
