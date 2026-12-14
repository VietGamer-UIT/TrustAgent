// TrustAgent API client. The browser only talks to its own origin; the Next.js server forwards the few
// /api/v1/* routes the UI uses to the backend and adds the API key there.

export type AuditStatus = 'compliant' | 'violation' | 'needs_review' | 'needs_confirmation' | 'out_of_scope'
export type FactValue = boolean | number | null
export type FactStatus = 'stated' | 'not_stated' | 'uncertain'

export interface Evidence {
  start: number
  end: number
  text: string
}

export interface FactRow {
  name: string
  label: string
  kind: 'boolean' | 'integer' | 'number'
  value: FactValue
  status: FactStatus
  source: 'keyword' | 'llm'
  evidence: Evidence[]
  used_by_rules: boolean
  needs_answer: boolean
}

export interface ScenarioFacts {
  scenario: string
  label: string
  facts: FactRow[]
}

export interface Extraction {
  extraction_id: string
  expires_at: string
  redacted_text: string
  extraction_mode: 'keyword' | 'llm'
  scenarios: ScenarioFacts[]
}

export interface Violation {
  rule: string
  title: string
  detail: string
  legal_reference: string
  quote: string
}

export interface MissingFact {
  scenario: string
  fact: string
  question: string
}

export interface ChangedFact {
  scenario: string
  fact: string
  label: string
  machine_value: FactValue
  confirmed_value: FactValue
}

export type CheckOutcomeKind = 'violated' | 'satisfied' | 'not_applicable' | 'undetermined'

export interface CheckOutcome {
  rule: string
  title: string
  legal_reference: string
  scenario: string
  outcome: CheckOutcomeKind
  missing: string[]
}

export interface Verdict {
  audit_id: string
  scenario: string
  status: Exclude<AuditStatus, 'needs_confirmation'>
  is_compliant: boolean
  facts_confirmed: true
  violations: Violation[]
  missing_facts: MissingFact[]
  changed_facts: ChangedFact[]
  checks: CheckOutcome[]
  explanation: string
}

export interface AuditRecord {
  id: string
  created_at: string
  user_input: string
  scenario_type: string
  status: AuditStatus
  basis: 'confirmed' | 'machine_read'
  violations: Violation[]
  missing_facts: MissingFact[]
  changed_facts: ChangedFact[]
  explanation: string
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

const detailOf = (body: unknown) => typeof (body as { detail?: unknown } | null)?.detail === 'string'

function detailMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return 'Dữ liệu gửi lên không hợp lệ.'
  return `Máy chủ trả về lỗi ${status}.`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } })
  } catch {
    throw new ApiError('Không kết nối được máy chủ. Thử lại sau ít phút.', 0)
  }
  const body = await res.json().catch(() => null)
  if (res.status === 429) throw new ApiError('Bạn đã kiểm tra nhiều lần liền. Thử lại sau 1 phút.', 429)
  if (res.status === 413) throw new ApiError('Mô tả dài quá 2.000 ký tự. Rút gọn rồi kiểm tra lại.', 413)
  if (res.status >= 502 && res.status <= 504 && !detailOf(body))
    throw new ApiError('Không kết nối được máy chủ. Thử lại sau ít phút.', res.status)
  if (!res.ok) throw new ApiError(detailMessage(body, res.status), res.status)
  return body as T
}

export function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : 'Lỗi không xác định.'
}

/** Step 1: read the facts of a description, with the words each one was read from. */
export function extractFacts(description: string, scenarios: string[] = []): Promise<Extraction> {
  return request('/api/v1/facts/extract', { method: 'POST', body: JSON.stringify({ description, scenarios }) })
}

/** Step 2: judge the facts the person confirmed; the result is saved in the audit log. */
export function verifyFacts(extractionId: string, facts: Record<string, Record<string, FactValue>>): Promise<Verdict> {
  return request('/api/v1/facts/verify', {
    method: 'POST',
    body: JSON.stringify({ extraction_id: extractionId, facts }),
  })
}

/** The saved checks with these ids (this browser's own history), newest first. At most 100 ids a call. */
export function auditsByIds(ids: string[]): Promise<AuditListResponse> {
  const query = new URLSearchParams({ ids: ids.join(','), limit: '100' })
  return request<AuditListResponse>(`/api/v1/forensics/audit?${query}`)
}

export interface Area {
  id: string
  name: string
  document: string
  keywords: string[]
}

export interface Rule {
  id: string
  area: string
  title: string
  citation: string
  quote: string
  threshold: string
}

export interface RuleList {
  areas: Area[]
  rules: Rule[]
}

/** The areas and rules TrustAgent checks, as the backend defines them. */
export function getRules(): Promise<RuleList> {
  return request<RuleList>('/api/v1/rules')
}
