import { afterEach, describe, expect, it, vi } from 'vitest'

import { apiError, json } from '@/test/renderApp'

import { ApiError, apiGet, apiRequest, setCsrfToken } from './client'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

describe('api client', () => {
  it('sends cookies and no CSRF header on GET', async () => {
    setCsrfToken('tok')
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: true }))
    vi.stubGlobal('fetch', fetchMock)

    await apiGet('/me')

    const init = fetchMock.mock.calls[0][1] as RequestInit
    expect(init.credentials).toBe('include')
    expect(init.headers).not.toHaveProperty('X-CSRF-Token')
  })

  it('sends the in-memory CSRF token on state-changing methods', async () => {
    setCsrfToken('tok')
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)

    for (const method of ['POST', 'PUT', 'PATCH', 'DELETE']) await apiRequest(method, '/x')

    for (const [, init] of fetchMock.mock.calls) {
      expect((init as RequestInit).headers).toHaveProperty('X-CSRF-Token', 'tok')
      expect((init as RequestInit).credentials).toBe('include')
    }
  })

  it('turns the error envelope and Retry-After into an ApiError', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          apiError(429, 'RATE_LIMITED', 'Too many', { headers: { 'Retry-After': '120' } }),
        ),
    )

    const error = await apiRequest('POST', '/auth/login', { body: {} }).catch((e) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 429, code: 'RATE_LIMITED', retryAfter: 120 })
  })

  it('fetches a fresh CSRF token after a page reload', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json({ csrf_token: 'fresh' }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)

    await apiRequest('POST', '/auth/logout')

    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/auth/csrf')
    expect(fetchMock.mock.calls[1][0]).toBe('/api/v1/auth/logout')
    expect(sentToken(fetchMock.mock.calls[1])).toBe('fresh')
  })

  it('does not fetch a CSRF token for login or register', async () => {
    const fetchMock = vi.fn<(url: string) => Promise<Response>>(() => Promise.resolve(json({})))
    vi.stubGlobal('fetch', fetchMock)

    await apiRequest('POST', '/auth/login', { body: {} })
    await apiRequest('POST', '/auth/register', { body: {} })

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(fetchMock.mock.calls.map(([url]) => url)).not.toContain('/api/v1/auth/csrf')
  })

  it('retries once when another tab replaced the token', async () => {
    setCsrfToken('stale')
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(apiError(403, 'CSRF_FAILED'))
      .mockResolvedValueOnce(json({ csrf_token: 'new' }))
      .mockResolvedValueOnce(json({ name: 'A' }))
    vi.stubGlobal('fetch', fetchMock)

    const result = await apiRequest('PATCH', '/me', { body: { name: 'A' } })

    expect(result).toEqual({ name: 'A' })
    expect(sentToken(fetchMock.mock.calls[2])).toBe('new')
  })

  it('gives up after one retry', async () => {
    setCsrfToken('stale')
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(apiError(403, 'CSRF_FAILED'))
      .mockResolvedValueOnce(json({ csrf_token: 'new' }))
      .mockResolvedValueOnce(apiError(403, 'CSRF_FAILED'))
    vi.stubGlobal('fetch', fetchMock)

    const error = await apiRequest('POST', '/auth/logout').catch((e) => e)

    expect(error).toMatchObject({ status: 403, code: 'CSRF_FAILED' })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it('does not retry other 403 errors', async () => {
    setCsrfToken('tok')
    const fetchMock = vi.fn().mockResolvedValue(apiError(403, 'FORBIDDEN'))
    vi.stubGlobal('fetch', fetchMock)

    await apiRequest('POST', '/x').catch(() => undefined)

    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('shares one token request between concurrent calls', async () => {
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(
        url.endsWith('/auth/csrf')
          ? json({ csrf_token: 'one' })
          : new Response(null, { status: 204 }),
      ),
    )
    vi.stubGlobal('fetch', fetchMock)

    await Promise.all([apiRequest('POST', '/a'), apiRequest('POST', '/b')])

    expect(fetchMock.mock.calls.filter(([url]) => url.endsWith('/auth/csrf'))).toHaveLength(1)
  })
})

function sentToken(call: unknown[]): string | undefined {
  const init = call[1] as RequestInit | undefined
  return (init?.headers as Record<string, string> | undefined)?.['X-CSRF-Token']
}
