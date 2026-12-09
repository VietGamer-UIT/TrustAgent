// Where the server-side proxy sends requests. The proxy adds the API key and forwards user text, so a wrong
// address leaks both to whoever runs that server. Production therefore needs an explicit https URL; plain
// http is accepted only for hosts that cannot be on the public internet (loopback, or a single-label name
// such as the `backend` service in docker-compose).

const PRIVATE_HTTP_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]'])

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
  if (url.protocol === 'http:' && (PRIVATE_HTTP_HOSTS.has(url.hostname) || !url.hostname.includes('.'))) return null
  return 'BACKEND_URL must use https:// (http only for localhost or a private service name)'
}
