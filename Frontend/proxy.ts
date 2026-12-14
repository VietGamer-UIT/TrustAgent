// Puts the whole UI behind HTTP basic auth (BASIC_AUTH_USER / BASIC_AUTH_PASSWORD).
// In production the UI refuses to serve anything until both are set, unless PUBLIC_TRIAL=true
// opens it to everyone on purpose (a public trial; the API key still stays on the server).

import { NextRequest, NextResponse } from 'next/server'

function safeEqual(a: string, b: string): boolean {
  // Constant-time for equal lengths; the length itself is not secret enough to matter here.
  if (a.length !== b.length) return false
  let diff = 0
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i)
  return diff === 0
}

function credentialsMatch(header: string | null, user: string, password: string): boolean {
  // RFC 7617: the scheme is case-insensitive and credentials are UTF-8.
  const match = header?.match(/^basic\s+(\S+)\s*$/i)
  if (!match) return false
  let decoded: string
  try {
    decoded = new TextDecoder('utf-8', { fatal: true }).decode(Uint8Array.from(atob(match[1]), (c) => c.charCodeAt(0)))
  } catch {
    return false
  }
  const sep = decoded.indexOf(':')
  if (sep < 0) return false
  const userOk = safeEqual(decoded.slice(0, sep), user)
  const passwordOk = safeEqual(decoded.slice(sep + 1), password)
  return userOk && passwordOk
}

export function proxy(req: NextRequest) {
  if (process.env.PUBLIC_TRIAL === 'true') return NextResponse.next()
  const user = process.env.BASIC_AUTH_USER
  const password = process.env.BASIC_AUTH_PASSWORD
  if (!user || !password) {
    if (process.env.NODE_ENV === 'production') {
      return new NextResponse('Chưa cấu hình BASIC_AUTH_USER và BASIC_AUTH_PASSWORD.', { status: 503 })
    }
    return NextResponse.next()
  }
  if (credentialsMatch(req.headers.get('authorization'), user, password)) {
    return NextResponse.next()
  }
  return new NextResponse('Cần đăng nhập.', {
    status: 401,
    headers: { 'WWW-Authenticate': 'Basic realm="TrustAgent", charset="UTF-8"' },
  })
}

export const config = {
  // /healthz stays open so the hosting platform can check the service.
  matcher: ['/((?!healthz$|_next/static/|_next/image$|favicon\.ico$).*)'],
}
