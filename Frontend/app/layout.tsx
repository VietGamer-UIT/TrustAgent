import './globals.css'

import { Analytics } from '@vercel/analytics/next'
import type { Metadata, Viewport } from 'next'
import { Archivo, Source_Serif_4 } from 'next/font/google'
import type { ReactNode } from 'react'

import { AskPanel } from '@/components/ask/AskPanel'
import { Sprite } from '@/components/brand/Sprite'
import { AppShell } from '@/components/layout/AppShell'
import { SiteFooter } from '@/components/layout/SiteFooter'
import { feedbackUrl } from '@/lib/feedback'
import { FeedbackProvider } from '@/lib/feedback-context'
import { THEME_SCRIPT } from '@/components/layout/ThemeSwitch'
import { ToastProvider } from '@/components/ui/Toast'
import { CurrentResultProvider } from '@/lib/current-result'
import { RulesProvider } from '@/lib/rules'

// Every page sits behind basic auth, so none may be stored by a shared cache (static pages default to s-maxage).
export const dynamic = 'force-dynamic'

// Archivo for the interface, Source Serif 4 for what reads as a document: the description and the law's words
// (DESIGN.md 4). Both carry every Vietnamese diacritic.
const ui = Archivo({ subsets: ['latin', 'vietnamese'], variable: '--font-ui', display: 'swap' })
const doc = Source_Serif_4({ subsets: ['latin', 'vietnamese'], variable: '--font-doc', display: 'swap' })

export const metadata: Metadata = {
  title: 'TrustAgent: đối chiếu mô tả nghiệp vụ với quy định',
  description: 'Đối chiếu mô tả nghiệp vụ với các quy định pháp luật Việt Nam, trích dẫn nguyên văn điều luật.',
}

export const viewport: Viewport = {
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: 'white' },
    { media: '(prefers-color-scheme: dark)', color: 'black' },
  ],
}

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="vi" className={`${ui.variable} ${doc.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <Sprite />
        <ToastProvider>
          <RulesProvider>
            <CurrentResultProvider>
              <FeedbackProvider on={feedbackUrl() !== null}>
                <AppShell>{children}</AppShell>
                <SiteFooter />
                <AskPanel />
              </FeedbackProvider>
            </CurrentResultProvider>
          </RulesProvider>
        </ToastProvider>
        {/* Vercel Web Analytics counts page views and visitors without cookies. Elsewhere (Docker, npm start)
            the script it loads does not exist, so it is left out. */}
        {process.env.VERCEL === '1' ? <Analytics /> : null}
      </body>
    </html>
  )
}
