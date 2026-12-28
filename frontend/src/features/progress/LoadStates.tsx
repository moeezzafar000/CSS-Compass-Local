import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'

import { analyticsErrorMessage } from './errors'

export function Loading() {
  return (
    <div role="status" className="space-y-3">
      <span className="sr-only">Loading…</span>
      <div className="h-24 animate-pulse rounded-lg bg-sage" />
      <div className="h-64 animate-pulse rounded-lg bg-sage" />
    </div>
  )
}

/** A failed query shows no figures at all: no data is not the same as zero (UC-10). */
export function Failed({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <div className="space-y-2">
      <Alert tone="error">{analyticsErrorMessage(error)}</Alert>
      <Button variant="secondary" onClick={onRetry}>
        Retry
      </Button>
    </div>
  )
}
