import { feedbackUrl } from '@/lib/feedback'

// Sends the visitor to the trial feedback form set in FEEDBACK_URL.
export const dynamic = 'force-dynamic'

export function GET() {
  const url = feedbackUrl()
  return url ? Response.redirect(url, 307) : new Response('Chưa có form góp ý.', { status: 404 })
}
