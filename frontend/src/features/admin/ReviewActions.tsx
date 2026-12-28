import { useState, type FormEvent } from 'react'

import type { ContentStatus, ReviewDecision } from '@/api/admin'
import { Button } from '@/components/ui/Button'
import { TextAreaField } from '@/components/ui/TextAreaField'

import { label } from './format'

/** API-32 transitions: which decisions each status allows. */
const ACTIONS: Record<ContentStatus, ReviewDecision[]> = {
  DRAFT: ['SUBMIT'],
  PENDING_REVIEW: ['APPROVE', 'REJECT'],
  PUBLISHED: ['WITHDRAW'],
  REJECTED: [],
  WITHDRAWN: ['RESTORE'],
}

const TEXT: Record<ReviewDecision, string> = {
  SUBMIT: 'Submit for review',
  APPROVE: 'Approve',
  REJECT: 'Reject',
  WITHDRAW: 'Withdraw',
  RESTORE: 'Restore as draft',
}

export function ReviewActions({
  status,
  name,
  busy,
  onDecide,
}: {
  status: ContentStatus
  /** What is being reviewed, for the accessible name of the buttons. */
  name: string
  busy: boolean
  onDecide: (decision: ReviewDecision, reason?: string) => void
}) {
  const [pending, setPending] = useState<'REJECT' | 'WITHDRAW' | 'RESTORE' | null>(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string>()

  function choose(decision: ReviewDecision) {
    if (decision === 'REJECT' || decision === 'WITHDRAW' || decision === 'RESTORE') {
      setPending(decision)
      setReason('')
      setError(undefined)
    } else onDecide(decision)
  }

  function confirm(event: FormEvent) {
    event.preventDefault()
    const text = reason.trim()
    if (!text) return setError('Give a reason.')
    if (text.length > 500) return setError('The reason must be at most 500 characters.')
    onDecide(pending!, text)
    setPending(null)
  }

  if (pending) {
    return (
      <form className="w-full space-y-2" onSubmit={confirm} noValidate>
        <TextAreaField
          label={`Reason to ${label(pending).toLowerCase()}`}
          rows={2}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          error={error}
        />
        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>
            Confirm {label(pending).toLowerCase()}
          </Button>
          <Button type="button" variant="secondary" onClick={() => setPending(null)}>
            Cancel
          </Button>
        </div>
      </form>
    )
  }
  return (
    <>
      {ACTIONS[status].map((decision) => (
        <Button
          key={decision}
          variant="secondary"
          disabled={busy}
          aria-label={`${TEXT[decision]}: ${name}`}
          onClick={() => choose(decision)}
        >
          {TEXT[decision]}
        </Button>
      ))}
    </>
  )
}
