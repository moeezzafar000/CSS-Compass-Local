import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { HealthPage } from './HealthPage'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('HealthPage', () => {
  it('shows live status when the API responds ok', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify({ status: 'ok' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)

    render(<HealthPage />)

    expect(await screen.findByText('API is live')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/health/live', expect.anything())
  })

  it('shows an error when the API is down', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 503 })))

    render(<HealthPage />)

    expect(await screen.findByText(/API unreachable/)).toBeInTheDocument()
  })
})
