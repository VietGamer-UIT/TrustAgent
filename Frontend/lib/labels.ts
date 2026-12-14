// Words shown for statuses, areas and fact readings. Status is always said in words; colour only repeats it.
import type { AuditStatus, CheckOutcomeKind, FactRow, FactValue } from '@/lib/api'

export const STATUS_LABELS: Record<AuditStatus, string> = {
  violation: 'Có vi phạm',
  needs_review: 'Chưa đủ thông tin',
  compliant: 'Không thấy vi phạm',
  needs_confirmation: 'Chưa ai xác nhận',
  out_of_scope: 'Chưa hỗ trợ',
}

/** One sentence on what the status means, for history rows and exports. */
export const STATUS_MEANING: Record<AuditStatus, string> = {
  violation: 'Dữ kiện đã xác nhận cho thấy ít nhất một quy tắc bị vi phạm.',
  compliant: 'Với dữ kiện đã xác nhận, mọi quy tắc áp dụng cho mô tả này đều được đáp ứng.',
  needs_review: 'Còn dữ kiện chưa rõ, nên chưa kết luận được. Các câu hỏi còn mở nằm bên dưới.',
  needs_confirmation: 'Kiểm tra một bước, dữ kiện chưa được xác nhận, nên đây chưa phải kết luận tuân thủ.',
  out_of_scope: 'Mô tả không thuộc lĩnh vực nào TrustAgent kiểm tra.',
}

export const STATUSES: AuditStatus[] = ['violation', 'needs_review', 'compliant', 'needs_confirmation', 'out_of_scope']

/** Colour class and mascot pose for each status (DESIGN.md 6.3, 10.2). Words always carry the status too. */
export const STATUS_TONE: Record<AuditStatus, 't-v' | 't-ok' | 't-open' | 't-na'> = {
  violation: 't-v',
  needs_review: 't-open',
  compliant: 't-ok',
  needs_confirmation: 't-open',
  out_of_scope: 't-na',
}
export const STATUS_POSE: Record<AuditStatus, 0 | 1 | 2 | 3 | 4> = {
  violation: 2,
  needs_review: 3,
  needs_confirmation: 3,
  compliant: 4,
  out_of_scope: 0,
}

/** Words and mark for one rule's outcome (DESIGN.md 10.2). */
export const OUTCOME: Record<CheckOutcomeKind, { label: string; cls: 'v' | 'ok' | 'open' | 'na' }> = {
  violated: { label: 'Vi phạm', cls: 'v' },
  satisfied: { label: 'Đáp ứng', cls: 'ok' },
  undetermined: { label: 'Thiếu thông tin', cls: 'open' },
  not_applicable: { label: 'Không áp dụng', cls: 'na' },
}

export const FACT_STATUS_LABELS: Record<FactRow['status'], string> = {
  stated: 'Mô tả nêu rõ',
  not_stated: 'Mô tả không nêu',
  uncertain: 'Đọc không chắc',
}

/** The unit a number fact is counted in, read from its label. */
export function unitOf(label: string): string {
  if (label.includes('(đồng)')) return 'đồng'
  if (label.includes('%')) return '%'
  if (label.startsWith('Số giờ')) return 'giờ'
  if (label.startsWith('Số năm')) return 'năm'
  if (label.includes('ngày làm việc')) return 'ngày làm việc'
  if (label.startsWith('Số ngày')) return 'ngày'
  if (label.startsWith('Số chủ thể')) return 'người'
  return ''
}

export function formatValue(value: FactValue, label = ''): string {
  if (value === null) return 'Chưa rõ'
  if (typeof value === 'boolean') return value ? 'Có' : 'Không'
  const unit = unitOf(label)
  return `${value.toLocaleString('vi-VN', { maximumFractionDigits: 10 })}${unit ? ` ${unit}` : ''}`
}

/** A typed number, read the way the UI writes numbers (vi-VN): "." groups thousands, "," marks decimals, spaces
 *  are ignored. undefined for an empty box; null for anything that is not a non-negative number of the right kind
 *  ("2.5" is not 2,5 or 25: ambiguous, so refused). */
export function parseAmount(raw: string, integer: boolean): number | null | undefined {
  const text = raw.replace(/\s+/g, '')
  if (!text) return undefined
  const match = /^(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?$/.exec(text)
  if (!match) return null
  const [, whole, fraction] = match
  if (integer && fraction !== undefined) return null
  const value = Number(`${whole.replaceAll('.', '')}${fraction !== undefined ? `.${fraction}` : ''}`)
  if (!Number.isFinite(value) || (integer && !Number.isSafeInteger(value))) return null
  return value
}

/** A label worded as a question ("... chưa", "... không") gets its question mark; a noun phrase stays as it is. */
export function asQuestion(label: string): string {
  return /\s(không|chưa)$/.test(label) ? `${label}?` : label
}
