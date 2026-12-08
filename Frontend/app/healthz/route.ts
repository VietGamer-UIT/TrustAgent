// Liveness for the hosting platform; excluded from basic auth in proxy.ts.
export const dynamic = 'force-dynamic'

export function GET() {
  return Response.json({ status: 'ok' })
}
