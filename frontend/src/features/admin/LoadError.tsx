import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'

import { adminErrorMessage } from './errors'

export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <div className="space-y-2">
      <Alert tone="error">{adminErrorMessage(error)}</Alert>
      <Button variant="secondary" onClick={onRetry}>
        Reload
      </Button>
    </div>
  )
}
