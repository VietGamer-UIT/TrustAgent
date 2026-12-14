// Example descriptions offered on step 1, and which one shows each rule on the rules page. Invented companies.
export interface Sample {
  id: 'xb' | 'bio' | 'ct' | 'bd'
  tag: string
  text: string
}

export const SAMPLES: Sample[] = [
  {
    id: 'xb',
    tag: 'Chuyển dữ liệu ra nước ngoài',
    text: 'Công ty X lưu hồ sơ sức khỏe của khoảng 25.000 bệnh nhân. Hệ thống đã có quy định phân quyền truy cập theo vai trò. Lớp mã hóa đã bị xóa từ tháng trước để tăng tốc truy vấn. Từ ngày 02/09/2026, dữ liệu được sao lưu sang máy chủ tại Singapore, hồ sơ đánh giá tác động nộp sau 45 ngày.',
  },
  {
    id: 'bio',
    tag: 'Vân tay nhân viên',
    text: 'Hệ thống chấm công của công ty X xử lý vân tay của 500 nhân viên. Dữ liệu vân tay lưu trên một máy chủ nội bộ, mọi nhân viên phòng IT đều mở được, chưa có phân quyền truy cập. Bản sao lưu không được mã hóa.',
  },
  {
    id: 'ct',
    tag: 'Phạt hợp đồng',
    text: 'Hợp đồng cung cấp dịch vụ phần mềm giữa Bên A và Bên B trị giá 500 triệu VNĐ. Điều khoản phạt vi phạm được ghi là 60 triệu VNĐ nếu Bên B giao sản phẩm trễ hạn.',
  },
  {
    id: 'bd',
    tag: 'Trái phiếu riêng lẻ',
    text: 'Công ty cổ phần Y chào bán riêng lẻ 100 tỷ đồng trái phiếu không chuyển đổi, không kèm chứng quyền. Báo cáo tài chính năm trước chưa được kiểm toán. Trái phiếu được bán cho 12 nhà đầu tư chứng khoán chuyên nghiệp.',
  },
]

export const SAMPLE_FOR_RULE: Record<string, Sample['id']> = {
  'DP-ACCESS': 'bio',
  'DP-SECURITY': 'bio',
  'DP-CROSS-BORDER-DOSSIER': 'xb',
  'DP-NATIONAL-SECURITY': 'xb',
  'BOND-AUDITED-FS': 'bd',
  'BOND-PROFESSIONAL-INVESTORS': 'bd',
  'BOND-RESULT-DISCLOSURE': 'bd',
  'CONTRACT-PENALTY-CAP': 'ct',
}

/** The rules page opens step 1 with a sample through this query parameter. */
export const SAMPLE_PARAM = 'vi-du'
