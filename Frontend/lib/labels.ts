// Words shown for statuses, areas and fact readings. Status is always said in words; colour only repeats it.
import type { AuditStatus, FactRow, FactValue } from '@/lib/api'

export const STATUS_LABELS: Record<AuditStatus, string> = {
  violation: 'Vi phạm',
  compliant: 'Tuân thủ các quy tắc đã kiểm tra',
  needs_review: 'Cần xem xét thêm',
  needs_confirmation: 'Chưa thấy vi phạm, dữ kiện chưa được xác nhận',
  out_of_scope: 'Ngoài phạm vi kiểm tra',
}

/** One sentence under the status, saying what it means for the reader. */
export const STATUS_MEANING: Record<AuditStatus, string> = {
  violation: 'Dữ kiện đã xác nhận cho thấy ít nhất một quy tắc bị vi phạm.',
  compliant: 'Với dữ kiện đã xác nhận, mọi quy tắc áp dụng cho mô tả này đều được đáp ứng.',
  needs_review: 'Còn dữ kiện chưa rõ, nên chưa kết luận được. Các câu hỏi còn mở nằm bên dưới.',
  needs_confirmation: 'Kiểm tra một bước, chưa ai xác nhận dữ kiện, nên đây chưa phải kết luận tuân thủ.',
  out_of_scope: 'Mô tả không thuộc lĩnh vực nào TrustAgent kiểm tra.',
}

export const STATUSES: AuditStatus[] = ['violation', 'needs_review', 'compliant', 'needs_confirmation', 'out_of_scope']

export const SCENARIO_LABELS: Record<string, string> = {
  vn_data_protection: 'Bảo vệ dữ liệu cá nhân (NĐ 356/2025)',
  vn_data_law: 'Dữ liệu quan trọng, dữ liệu cốt lõi (NĐ 165/2025)',
  vn_bond: 'Trái phiếu doanh nghiệp riêng lẻ (NĐ 200/2026)',
  vn_tax_mgmt: 'Quản lý thuế (NĐ 252/2026)',
  vn_tax_register: 'Đăng ký thuế (TT 90/2026)',
  vn_contract_penalty: 'Phạt vi phạm hợp đồng (Điều 301 Luật Thương mại 2005)',
  unknown: 'Chưa xác định',
}

export const AREAS = Object.keys(SCENARIO_LABELS).filter((s) => s !== 'unknown')

export function scenarioLabel(scenario: string | null | undefined): string {
  if (!scenario) return SCENARIO_LABELS.unknown
  return SCENARIO_LABELS[scenario] ?? scenario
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
