// TrustAgent API client. The browser only talks to its own origin; the
// Next.js server forwards /api/v1/* to the backend.

export interface ForensicsViolation {
  rule_name: string
  rule_description: string
  severity: string
  violation_detail: string
  legal_reference: string
}

export interface ForensicsVerifyResponse {
  audit_id: string
  scenario_type: string
  z3_status: string
  is_compliant: boolean
  violations: ForensicsViolation[]
  legal_thresholds: Record<string, unknown>
  explanation: string
  extraction_mode: string
  duration_ms: number
}

export interface ForensicsAuditRecord {
  id: string
  created_at: string
  user_input: string
  scenario_type: string | null
  legal_thresholds: Record<string, unknown> | null
  z3_status: string | null
  is_compliant: boolean | null
  violations: Partial<ForensicsViolation>[] | null
  explanation: string | null
  duration_ms: number | null
}

export interface ForensicsAuditListResponse {
  items: ForensicsAuditRecord[]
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
export function forensicsVerify(userInput: string): Promise<ForensicsVerifyResponse> {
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
  is_compliant?: boolean
} = {}): Promise<ForensicsAuditListResponse> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) query.set(key, String(value))
  }
  const qs = query.toString()
  return request(`/api/v1/forensics/audit${qs ? `?${qs}` : ''}`)
}
