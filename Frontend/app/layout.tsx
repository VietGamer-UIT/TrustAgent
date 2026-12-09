import './globals.css'
import type { Metadata } from 'next'
import { Be_Vietnam_Pro, Noto_Serif } from 'next/font/google'
import { ReactNode } from 'react'
import { AppShell } from '@/components/layout/AppShell'

// Every page sits behind basic auth, so none may be stored by a shared cache (static pages default to s-maxage).
export const dynamic = 'force-dynamic'

// Both faces carry every Vietnamese diacritic: Be Vietnam Pro for the interface, Noto Serif for the description
// and the legal text, which read as documents.
const sans = Be_Vietnam_Pro({
  subsets: ['latin', 'vietnamese'],
  variable: '--font-sans',
  weight: ['400', '500', '600', '700'],
  display: 'swap',
})

const serif = Noto_Serif({
  subsets: ['latin', 'vietnamese'],
  variable: '--font-serif',
  weight: ['400', '600'],
  display: 'swap',
})

export const metadata: Metadata = {
  title: 'TrustAgent: đối chiếu mô tả nghiệp vụ với quy định',
  description: 'Đọc dữ kiện từ mô tả, người dùng xác nhận, quy tắc đã mã hóa đưa ra kết luận.',
}

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="vi" className={`${sans.variable} ${serif.variable}`}>
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  )
}
