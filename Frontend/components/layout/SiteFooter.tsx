import Link from 'next/link'

import { Icon, Mascot } from '@/components/brand/Mascot'
import { FEEDBACK_PATH, feedbackUrl } from '@/lib/feedback'

const CONTACT: [string, string, string][] = [
  ['https://viet-gamer.vercel.app', 'web', 'Portfolio'],
  ['https://www.linkedin.com/in/vietgamervg', 'in', 'LinkedIn'],
  ['https://github.com/VietGamer-UIT', 'gh', 'GitHub'],
  ['https://www.facebook.com/VietGamerVG', 'fb', 'Facebook'],
  ['mailto:skyvdygaming@gmail.com', 'mail', 'skyvdygaming@gmail.com'],
]

// Every page is rendered per request (app/layout.tsx), so the year turns over without a deploy.
// The server runs in UTC; the year follows Vietnam.
const YEAR = new Intl.DateTimeFormat('en', { year: 'numeric', timeZone: 'Asia/Ho_Chi_Minh' })

export function SiteFooter() {
  return (
    <footer className="foot">
      <div className="foot-in">
        <Link className="brand" href="/">
          <Mascot />
          <span>
            Trust<span className="tg">Agent</span>
          </span>
        </Link>
        <p className="about">Đối chiếu mô tả nghiệp vụ với các quy định pháp luật Việt Nam, trích dẫn nguyên văn điều luật.</p>
        <div className="contact">
          <h2>Liên hệ tác giả</h2>
          <nav aria-label="Liên hệ tác giả">
            {CONTACT.map(([href, icon, label]) => (
              <a key={href} href={href} {...(href.startsWith('http') ? { target: '_blank', rel: 'noopener noreferrer' } : {})}>
                <Icon name={icon} />
                {label}
              </a>
            ))}
            {feedbackUrl() && (
              <a href={FEEDBACK_PATH} target="_blank" rel="noopener noreferrer">
                <Icon name="mail" />
                Góp ý
              </a>
            )}
          </nav>
        </div>
        <div className="copy">
          <span>© {YEAR.format(new Date())} Đoàn Hoàng Việt (Việt Gamer)</span>
          <span>Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý.</span>
        </div>
      </div>
    </footer>
  )
}
