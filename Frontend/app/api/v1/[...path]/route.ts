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
  return Response.json({ detail }, { status })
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

  const headers = new Headers({ 'Content-Type': upstream.headers.get('content-type') ?? 'application/json' })
  const requestId = upstream.headers.get('x-request-id')
  if (requestId) headers.set('X-Request-ID', requestId)
  return new Response(upstream.body, { status: upstream.status, headers })
}

export { forward as GET, forward as POST }
