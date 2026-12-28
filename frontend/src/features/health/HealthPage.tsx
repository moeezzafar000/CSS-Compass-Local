import { useEffect, useState } from 'react'

import { getHealthLive } from '@/api/health'

type State = { kind: 'loading' } | { kind: 'ok' } | { kind: 'error'; message: string }

export function HealthPage() {
  const [state, setState] = useState<State>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    getHealthLive(controller.signal)
      .then(() => setState({ kind: 'ok' }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setState({ kind: 'error', message: error instanceof Error ? error.message : 'Unknown' })
      })
    return () => controller.abort()
  }, [])

  return (
    <main className="flex min-h-screen items-center justify-center bg-canvas p-6">
      <section className="w-full max-w-md rounded-lg border border-line bg-surface p-8">
        <h1>CSS Compass AI</h1>
        <p className="mt-1 text-sm text-muted">Development skeleton</p>
        <div className="mt-6 flex items-center gap-3" role="status">
          <span
            className={`h-3 w-3 rounded-full ${
              state.kind === 'ok'
                ? 'bg-success'
                : state.kind === 'error'
                  ? 'bg-error'
                  : 'animate-pulse bg-edge'
            }`}
            aria-hidden="true"
          />
          <span className="text-sm text-muted">
            {state.kind === 'loading' && 'Checking API…'}
            {state.kind === 'ok' && 'API is live'}
            {state.kind === 'error' && `API unreachable: ${state.message}`}
          </span>
        </div>
      </section>
    </main>
  )
}
