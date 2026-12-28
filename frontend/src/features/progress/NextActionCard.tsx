import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import { getNextAction, type NextAction, type RecommendationItem } from '@/api/recommendations'
import { Badge } from '@/components/ui/Badge'
import { ButtonLink } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { label as titleCase } from '@/features/admin/format'
import { practiceLink, resourceLink } from '@/features/recommendations/links'
import { whyText } from '@/features/recommendations/whyText'

import { Failed } from './LoadStates'

function PracticeAction({ action }: { action: NextAction }) {
  if (!action.item) return null
  if (action.practice_questions === 0) {
    return (
      <p className="text-[15px] text-muted">
        There are no approved practice questions for this topic yet.
      </p>
    )
  }
  return (
    <ButtonLink to={practiceLink(action.item.practice)} variant="secondary">
      Practise this topic ({action.practice_questions}{' '}
      {action.practice_questions === 1 ? 'question' : 'questions'})
    </ButtonLink>
  )
}

function Alternative({ item }: { item: RecommendationItem }) {
  const [lead] = item.resources
  if (!lead) return null
  return (
    <p className="text-[15px]">
      Meanwhile, you could read{' '}
      <Link to={resourceLink(lead)} className="font-medium underline underline-offset-2">
        {lead.title}
      </Link>
      {item.topic_name ? ` (${item.topic_name})` : ''}.
    </p>
  )
}

function Body({ action }: { action: NextAction }) {
  const { item } = action
  if (action.state === 'NONE' || !item) {
    return <p>{action.message}</p>
  }
  const where = [item.subject_name, item.topic_name].filter(Boolean).join(' · ')
  const [lead] = item.resources
  return (
    <>
      <p className="text-[13px] text-muted">{where}</p>
      <p>
        {action.cold_start && <Badge>Starting suggestion</Badge>} {whyText(item)}
      </p>
      {lead ? (
        <p>
          Next: read{' '}
          <Link to={resourceLink(lead)} className="font-medium underline underline-offset-2">
            {lead.title}
          </Link>{' '}
          <span className="text-muted">({titleCase(lead.type)})</span>.
        </p>
      ) : (
        <p>
          <strong>No approved study material for this topic yet.</strong> Practise it instead, or
          check back after new material is approved.
        </p>
      )}
      {action.alternative && <Alternative item={action.alternative} />}
      <div className="flex flex-wrap items-center gap-3">
        {lead && (
          <ButtonLink to={resourceLink(lead)} variant="secondary">
            Open {lead.type === 'VIDEO' ? 'lecture' : 'material'}
          </ButtonLink>
        )}
        <PracticeAction action={action} />
      </div>
      <p className="text-[13px] text-muted">
        Based on your marked practice and the approved syllabus. Study guidance only, not a
        prediction of any exam result.
      </p>
    </>
  )
}

/** FR-070: the next recommended action, the data behind it, and a link or an explicit no-resource state. */
export function NextActionCard() {
  const query = useQuery({
    queryKey: ['me', 'next-action'],
    queryFn: ({ signal }) => getNextAction(signal),
  })
  return (
    <Card className="space-y-2" aria-labelledby="next-action-title">
      <p className="eyebrow">All subjects · Full history</p>
      <h2 id="next-action-title">Your next step</h2>
      {query.isPending && (
        <div role="status">
          <span className="sr-only">Loading…</span>
          <div className="h-20 animate-pulse rounded-lg bg-sage" />
        </div>
      )}
      {query.isError && <Failed error={query.error} onRetry={() => query.refetch()} />}
      {query.isSuccess && <Body action={query.data} />}
    </Card>
  )
}
