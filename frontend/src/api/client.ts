/**
 * Fetch wrapper for the backend. All calls go through /api/v1 (proxied by Vite in dev).
 *
 * - Sends the session cookie on every call (credentials: 'include').
 * - Keeps the CSRF token from login in memory only and sends it as X-CSRF-Token on
 *   POST/PUT/PATCH/DELETE. It is never written to localStorage or sessionStorage.
 * - A page reload loses that token, and the server keeps only its hash, so before the first
 *   state-changing call after a reload we ask GET /auth/csrf for a fresh one. That replaces
 *   the token of any other open tab; that tab gets CSRF_FAILED once, fetches a new token and
 *   retries once, so both tabs keep working.
 * - Turns the backend error envelope { error: { code, message, fields } } into ApiError.
 */
export const API_BASE = '/api/v1'

export interface FieldIssue {
  path: string
  issue: string
}

interface ErrorEnvelope {
  error?: {
    code?: string
    message?: string
    retryable?: boolean
    request_id?: string
    fields?: FieldIssue[] | null
  }
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: FieldIssue[]
  /** Seconds from the Retry-After header (429), when the server sent one. */
  readonly retryAfter: number | null

  constructor(
    status: number,
    message: string,
    options: { code?: string; fields?: FieldIssue[]; retryAfter?: number | null } = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = options.code ?? 'REQUEST_FAILED'
    this.fields = options.fields ?? []
    this.retryAfter = options.retryAfter ?? null
  }
}

let csrfToken: string | null = null

export function setCsrfToken(token: string | null): void {
  csrfToken = token
}

export function getCsrfToken(): string | null {
  return csrfToken
}

const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])
/** Called before a session exists, so they need no CSRF token. */
const PUBLIC_PATHS = new Set(['/auth/login', '/auth/register'])

let pendingToken: Promise<string> | null = null

/** GET /auth/csrf. Concurrent callers share one request, so they end up with the same token. */
function fetchCsrfToken(): Promise<string> {
  pendingToken ??= apiGet<{ csrf_token: string }>('/auth/csrf')
    .then((body) => {
      csrfToken = body.csrf_token
      return body.csrf_token
    })
    .finally(() => {
      pendingToken = null
    })
  return pendingToken
}

function parseRetryAfter(value: string | null): number | null {
  if (value === null) return null
  const seconds = Number(value)
  if (Number.isFinite(seconds) && seconds >= 0) return Math.ceil(seconds)
  const date = Date.parse(value)
  if (Number.isNaN(date)) return null
  return Math.max(0, Math.ceil((date - Date.now()) / 1000))
}

async function toApiError(response: Response, method: string, path: string): Promise<ApiError> {
  let envelope: ErrorEnvelope = {}
  try {
    envelope = (await response.json()) as ErrorEnvelope
  } catch {
    // Not JSON (proxy error, empty body): keep the generic message.
  }
  const detail = envelope.error ?? {}
  return new ApiError(
    response.status,
    detail.message ?? `${method} ${path} failed with ${response.status}`,
    {
      code: detail.code,
      fields: detail.fields ?? [],
      retryAfter: parseRetryAfter(response.headers.get('Retry-After')),
    },
  )
}

export async function apiRequest<T>(
  method: string,
  path: string,
  options: { body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  // The browser sets the multipart Content-Type (with its boundary) for FormData itself.
  const form = options.body instanceof FormData ? options.body : undefined
  const json = options.body === undefined || form ? undefined : JSON.stringify(options.body)
  const needsCsrf = UNSAFE_METHODS.has(method) && !PUBLIC_PATHS.has(path)
  const send = (token: string | null) => {
    const headers: Record<string, string> = { Accept: 'application/json' }
    if (json !== undefined) headers['Content-Type'] = 'application/json'
    if (UNSAFE_METHODS.has(method) && token) headers['X-CSRF-Token'] = token
    return fetch(`${API_BASE}${path}`, {
      method,
      headers,
      credentials: 'include',
      body: form ?? json,
      signal: options.signal,
    })
  }

  // After a reload there is no token yet: get one for this session first.
  const sentToken = needsCsrf && !csrfToken ? await fetchCsrfToken() : csrfToken
  let response = await send(sentToken)
  if (needsCsrf && response.status === 403) {
    const error = await toApiError(response.clone(), method, path)
    if (error.code === 'CSRF_FAILED') {
      // Another tab replaced our token. Reuse a token another call already fetched,
      // otherwise get a fresh one, and retry once.
      const token = csrfToken && csrfToken !== sentToken ? csrfToken : await fetchCsrfToken()
      response = await send(token)
    }
  }
  if (!response.ok) throw await toApiError(response, method, path)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export function apiGet<T>(path: string, init?: { signal?: AbortSignal | null }): Promise<T> {
  return apiRequest<T>('GET', path, { signal: init?.signal ?? undefined })
}
