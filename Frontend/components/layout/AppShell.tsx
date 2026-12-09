'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { ReactNode } from 'react'
import { cn } from '@/lib/utils'

const NAV = [
  { href: '/', label: 'Kiểm tra' },
  { href: '/audit-trail', label: 'Nhật ký' },
] as const

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname()
  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:bg-sheet focus:p-2">
        Bỏ qua thanh điều hướng
      </a>
      <header className="no-print border-b border-rule bg-sheet">
        <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3 sm:px-6">
          <Link href="/" className="text-base font-bold tracking-tight text-ink">
            TrustAgent
          </Link>
          <nav aria-label="Trang">
            <ul className="flex gap-1">
              {NAV.map(({ href, label }) => {
                const active = href === '/' ? pathname === '/' : pathname.startsWith(href)
                return (
                  <li key={href}>
                    <Link
                      href={href}
                      aria-current={active ? 'page' : undefined}
                      className={cn(
                        'inline-flex min-h-[44px] items-center rounded-md px-3 text-sm font-medium',
                        active ? 'font-semibold text-ink underline decoration-2 underline-offset-8' : 'text-ink-soft hover:text-ink',
                      )}
                    >
                      {label}
                    </Link>
                  </li>
                )
              })}
            </ul>
          </nav>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-[1280px] px-4 py-6 sm:px-6 sm:py-8">
        {children}
      </main>
    </div>
  )
}
