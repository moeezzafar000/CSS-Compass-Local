import { Link } from 'react-router'

import { Badge, type BadgeTone } from '@/components/ui/Badge'
import { Button, ButtonLink } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import type { RecommendationItem, RecLabel } from '@/api/recommendations'
import { label as titleCase } from '@/features/admin/format'

import { practiceLink, resourceLink } from './links'
import { whyText } from './whyText'

const LABELS: Record<RecLabel | 'NONE', { text: string; tone: BadgeTone }> = {
  NEEDS_PRACTICE: { text: 'Weak area', tone: 'warning' },
  DEVELOPING: { text: 'Developing', tone: 'info' },
  STRONG: { text: 'Strong', tone: 'success' },
  INSUFFICIENT_EVIDENCE: { text: 'Not enough data yet', tone: 'neutral' },
  NONE: { text: 'Not practised yet', tone: 'neutral' },
}

export function RecommendationCard({
  item,
  position,
  onDismiss,
}: {
  item: RecommendationItem
  position: number
  onDismiss: () => void
}) {
  const tag = LABELS[item.label ?? 'NONE']
  const [lead] = item.resources
  const where = [item.subject_name, item.topic_name].filter(Boolean).join(' · ')
  const primary = position === 1
  return (
    <Card className={'min-w-0 space-y-4 ' + (primary ? 'study-priority' : '')}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="eyebrow">{primary ? 'Start here' : 'Next · ' + position}</p>
        <Badge tone={tag.tone}>{tag.text}</Badge>
      </div>
      <div className={primary ? 'grid gap-5 lg:grid-cols-2' : 'space-y-4'}>
        <div className="space-y-3">
          <h3 className={primary ? 'text-3xl' : 'text-xl'}>
            {item.topic_name ?? 'Suggested topic'}
          </h3>
          <p className="text-sm text-muted">{where}</p>
          <p className="text-[15px] leading-relaxed">{whyText(item)}</p>
        </div>
        <div className="space-y-3 rounded-xl bg-sage/60 p-4">
          {lead && (
            <>
              <p className="eyebrow">
                {lead.type === 'VIDEO' ? 'Watch' : 'Read'} first · {titleCase(lead.type)}{' '}
                {lead.year}
              </p>
              <Link
                to={resourceLink(lead)}
                className="block font-semibold text-heading underline underline-offset-4"
              >
                {lead.title}
              </Link>
              {item.resources.length > 1 && (
                <details>
                  <summary className="cursor-pointer text-sm">
                    More resources ({item.resources.length - 1})
                  </summary>
                  {item.resources.slice(1).map((resource) => (
                    <Link
                      key={resource.id}
                      to={resourceLink(resource)}
                      className="block py-1 text-sm underline"
                    >
                      {resource.title}
                    </Link>
                  ))}
                </details>
              )}
            </>
          )}
          <div className="flex flex-wrap gap-2">
            {lead && (
              <ButtonLink to={resourceLink(lead)} variant="secondary">
                Open {lead.type === 'VIDEO' ? 'lecture' : 'material'}
              </ButtonLink>
            )}
            {item.practice_available === false ? (
              <>
                <p className="text-sm text-muted">
                  No quiz is available here yet. Draft a short argument and check it against the
                  reading.
                </p>
                <ButtonLink
                  to={
                    '/assistant?subject=' +
                    item.subject_id +
                    '&topic=' +
                    item.topic_id +
                    '&mode=IMPROVE'
                  }
                >
                  Review my draft
                </ButtonLink>
              </>
            ) : (
              <ButtonLink to={practiceLink(item.practice)}>Practise this topic</ButtonLink>
            )}
          </div>
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-2">
        <Link
          to={'/assistant?subject=' + item.subject_id + '&topic=' + item.topic_id}
          className="text-sm font-medium text-action underline"
        >
          Ask about this topic
        </Link>
        <Button variant="ghost" onClick={onDismiss}>
          Not now
        </Button>
      </div>
    </Card>
  )
}
