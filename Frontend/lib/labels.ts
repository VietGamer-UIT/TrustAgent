// Display labels shared by the check page and the audit log.
import type { AuditStatus } from '@/lib/api'

export const STATUS_LABELS: Record<AuditStatus, string> = {
  violation: 'Vi phạm',
  compliant: 'Tuân thủ các quy tắc đã kiểm tra',
  needs_review: 'Cần xem xét thêm',
  needs_confirmation: 'Chưa thấy vi phạm, cần xác nhận dữ kiện',
  out_of_scope: 'Ngoài phạm vi',
}

export const STATUS_TONE: Record<AuditStatus, { text: string; ring: string; badge: string; glow: string }> = {
  violation: {
    text: 'text-red-400',
    ring: 'ring-1 ring-red-400/25 shadow-[0_0_40px_rgba(239,68,68,0.12)]',
    badge: 'bg-red-500/15 text-red-300 ring-1 ring-red-400/30',
    glow: 'bg-red-500/20',
  },
  compliant: {
    text: 'text-emerald-400',
    ring: 'ring-1 ring-emerald-400/25 shadow-[0_0_40px_rgba(16,185,129,0.12)]',
    badge: 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-400/30',
    glow: 'bg-emerald-500/20',
  },
  needs_review: {
    text: 'text-amber-400',
    ring: 'ring-1 ring-amber-400/25',
    badge: 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-400/30',
    glow: 'bg-amber-500/15',
  },
  needs_confirmation: {
    text: 'text-amber-400',
    ring: 'ring-1 ring-amber-400/25',
    badge: 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-400/30',
    glow: 'bg-amber-500/15',
  },
  out_of_scope: {
    text: 'text-slate-300',
    ring: 'ring-1 ring-white/10',
    badge: 'bg-white/5 text-slate-300 ring-1 ring-white/15',
    glow: 'bg-slate-500/10',
  },
}

export const SCENARIO_LABELS: Record<string, string> = {
  vn_data_protection: 'Bảo vệ dữ liệu cá nhân (NĐ 356/2025)',
  vn_data_law: 'Dữ liệu quan trọng, dữ liệu cốt lõi (NĐ 165/2025)',
  vn_bond: 'Trái phiếu doanh nghiệp riêng lẻ (NĐ 200/2026)',
  vn_tax_mgmt: 'Quản lý thuế (NĐ 252/2026)',
  vn_tax_register: 'Đăng ký thuế (TT 90/2026)',
  vn_contract_penalty: 'Phạt vi phạm hợp đồng (Điều 301 Luật Thương mại 2005)',
  unknown: 'Chưa xác định',
}

export function scenarioLabel(scenario: string | null | undefined): string {
  if (!scenario) return SCENARIO_LABELS.unknown
  return SCENARIO_LABELS[scenario] ?? scenario
}
