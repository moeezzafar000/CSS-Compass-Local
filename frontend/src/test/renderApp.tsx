import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'

import { createQueryClient } from '@/api/queryClient'
import { AppRoutes } from '@/AppRoutes'
import { AuthProvider } from '@/features/auth/AuthProvider'

/** Render the real routes at `path` with a fresh query cache (no retries). */
export function renderApp(path: string) {
  const client = createQueryClient()
  client.setDefaultOptions({ queries: { retry: false } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

export function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}

export function apiError(
  status: number,
  code: string,
  message = 'error',
  extra: { fields?: { path: string; issue: string }[]; headers?: Record<string, string> } = {},
): Response {
  return json(
    {
      error: {
        code,
        message,
        retryable: false,
        request_id: 'req_test',
        fields: extra.fields ?? null,
      },
    },
    status,
    extra.headers,
  )
}

export const ME = {
  id: 'u1',
  email: 'sara@example.test',
  name: 'Sara Khan',
  role: 'STUDENT',
  status: 'ACTIVE',
  reviewer_capability: false,
  created_at: '2026-12-01T00:00:00Z',
  preferences: { target_exam_year: null, optional_subjects: [] },
}

type Handler = (init: RequestInit) => Response
/** Stub fetch with handlers keyed by "METHOD /path"; unknown calls fail the test. */
export function mockApi(routes: Record<string, Handler | Handler[]>) {
  const queues = Object.fromEntries(
    Object.entries(routes).map(([key, value]) => [key, Array.isArray(value) ? [...value] : value]),
  )
  const fetchMock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? 'GET'} ${url.replace('/api/v1', '')}`
    const entry = queues[key]
    if (!entry) throw new Error(`Unexpected request ${key}`)
    const handler = Array.isArray(entry) ? (entry.length > 1 ? entry.shift()! : entry[0]) : entry
    return handler(init)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}
