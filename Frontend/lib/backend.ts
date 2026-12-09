// Where the server-side proxy sends requests. The proxy adds the API key and forwards user text, so a wrong
// address leaks both to whoever runs that server. Production therefore needs an explicit https URL; plain
// http is accepted only for loopback and for docker-compose's `backend` service. Not any bare name: a single
// label can be answered by DNS search domains or local name broadcasts (LLMNR, NetBIOS).

const PRIVATE_HTTP_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]', 'backend'])

/** The reason BACKEND_URL is unusable in production, or null when it is fine. */
export function backendUrlProblem(value: string | undefined): string | null {
  if (!value) return 'BACKEND_URL is not set'
  let url: URL
  try {
    url = new URL(value)
  } catch {
    return 'BACKEND_URL is not a URL'
  }
  if (url.protocol === 'https:') return null
  if (url.protocol === 'http:' && (PRIVATE_HTTP_HOSTS.has(url.hostname))) return null
  return 'BACKEND_URL must use https:// (http only for localhost or the docker-compose backend)'
}
