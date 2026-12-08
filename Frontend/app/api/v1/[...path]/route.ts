// Server-side proxy from the browser to the TrustAgent API.
// The API key lives only in this server's environment (BACKEND_API_KEY, never NEXT_PUBLIC_*),
// so it is never shipped to the browser. Only the routes the UI needs are forwarded.

import { NextRequest } from 'next/server'

export const dynamic = 'force-dynamic'
export const runtime = 'nodejs'

const MAX_BODY_CHARS = 16_000

const ROUTES: ReadonlyArray<readonly [string, RegExp]> = [
  ['POST', /^forensics\/verify$/],
  ['GET', /^forensics\/audit$/],
  ['GET', /^forensics\/audit\/[0-9a-f-]{36}$/],
]

function json(status: number, detail: string) {
  return Response.json({ detail }, { status, headers: { 'Cache-Control': 'no-store' } })
}

// Browsers send basic-auth credentials with cross-site form posts too, so a write must prove it
// comes from this site: JSON only (a plain HTML form cannot send it) and no foreign origin.
function crossSiteRejection(req: NextRequest): Response | null {
  const contentType = (req.headers.get('content-type') ?? '').split(';')[0].trim().toLowerCase()
  if (contentType !== 'application/json') return json(415, 'Chỉ nhận dữ liệu JSON.')
  const site = req.headers.get('sec-fetch-site')
  if (site && site !== 'same-origin') return json(403, 'Yêu cầu không đến từ trang TrustAgent.')
  const origin = req.headers.get('origin')
  if (origin && !sameHost(origin, req.headers.get('host'))) return json(403, 'Yêu cầu không đến từ trang TrustAgent.')
  return null
}

function sameHost(origin: string, host: string | null): boolean {
  try {
    return host !== null && new URL(origin).host === host // "null" or junk origins throw: rejected
  } catch {
    return false
  }
}

async function forward(req: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const subpath = (await params).path.join('/')
  if (!ROUTES.some(([method, pattern]) => method === req.method && pattern.test(subpath))) {
    return json(404, 'Không tìm thấy.')
  }

  const backend = process.env.BACKEND_URL
  const apiKey = process.env.BACKEND_API_KEY
  if (!backend || !apiKey) {
    return json(503, 'Máy chủ giao diện chưa được cấu hình kết nối tới API.')
  }

  let body: string | undefined
  if (req.method !== 'GET') {
    const rejected = crossSiteRejection(req)
    if (rejected) return rejected
    body = await req.text()
    if (body.length > MAX_BODY_CHARS) return json(413, 'Dữ liệu gửi lên quá lớn.')
  }

  const target = new URL(`/api/v1/${subpath}`, backend)
  target.search = req.nextUrl.search

  let upstream: Response
  try {
    upstream = await fetch(target, {
      method: req.method,
      headers: { 'Content-Type': 'application/json', 'X-API-Key': apiKey },
      body,
      cache: 'no-store',
      signal: AbortSignal.timeout(60_000),
    })
  } catch {
    return json(502, 'Không kết nối được tới API. Vui lòng thử lại.')
  }

  const headers = new Headers({
    'Content-Type': upstream.headers.get('content-type') ?? 'application/json',
    'Cache-Control': 'no-store',
  })
  const requestId = upstream.headers.get('x-request-id')
  if (requestId) headers.set('X-Request-ID', requestId)
  return new Response(upstream.body, { status: upstream.status, headers })
}

export { forward as GET, forward as POST }
