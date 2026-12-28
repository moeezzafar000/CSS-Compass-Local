import type { ContentStatus } from '@/api/admin'
import { Badge, type BadgeTone } from '@/components/ui/Badge'

import { label } from './format'

const TONES: Record<ContentStatus, BadgeTone> = {
  DRAFT: 'neutral',
  PENDING_REVIEW: 'warning',
  PUBLISHED: 'success',
  REJECTED: 'error',
  WITHDRAWN: 'neutral',
}

export function StatusBadge({ status }: { status: ContentStatus }) {
  return <Badge tone={TONES[status]}>{label(status)}</Badge>
}
