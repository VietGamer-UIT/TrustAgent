'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import type { ReactNode } from 'react'

import { Icon, Mascot } from '@/components/brand/Mascot'
import { ThemeSwitch } from '@/components/layout/ThemeSwitch'

const TABS = [
  { href: '/', label: 'Kiểm tra', icon: 'check' },
  { href: '/audit-trail', label: 'Nhật ký', icon: 'log' },
  { href: '/quy-dinh', label: 'Quy định', icon: 'book' },
] as const

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname()
  return (
    <>
      <a className="skip" href="#main">
        Chuyển tới nội dung chính
      </a>
      <header className="bar">
        <div className="bar-in">
          <Link className="brand" href="/" aria-label="TrustAgent, về trang kiểm tra">
            <Mascot />
            <b>
              Trust<span className="tg">Agent</span>
            </b>
          </Link>
          <nav className="tabs" aria-label="Trang">
            {TABS.map(({ href, label, icon }) => {
              const active = href === '/' ? pathname === '/' : pathname.startsWith(href)
              return (
                <Link key={href} className="tab" href={href} aria-current={active ? 'page' : undefined}>
                  <Icon name={icon} />
                  {label}
                </Link>
              )
            })}
          </nav>
          <div className="end">
            <ThemeSwitch />
            <a
              className="gh"
              href="https://github.com/VietGamer-UIT/TrustAgent"
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Mã nguồn TrustAgent trên GitHub"
            >
              <Icon name="gh" />
              <span>Mã nguồn</span>
            </a>
          </div>
        </div>
      </header>
      <main id="main" className="fade" key={pathname}>
        {children}
      </main>
    </>
  )
}
