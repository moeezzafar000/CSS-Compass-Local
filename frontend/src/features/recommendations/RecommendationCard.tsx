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
  return (
    <Card className="space-y-3">
      <div className="flex items-center gap-3">
        <span className="font-serif text-xl text-muted">{position}.</span>
        <h3 className="flex-1">
          {lead ? (
            <Link to={resourceLink(lead)} className="underline underline-offset-2">
              {lead.title}
            </Link>
          ) : (
            (item.topic_name ?? 'Suggested topic')
          )}
        </h3>
        <Badge tone={tag.tone}>{tag.text}</Badge>
      </div>
      {where && <p className="text-[13px] text-muted">{where}</p>}
      <p>Why: {whyText(item)}</p>
      <ul className="space-y-1 text-[15px]">
        {item.resources.map((resource, index) => (
          <li key={resource.id} className="flex flex-wrap items-center gap-2">
            <Badge>{titleCase(resource.type)}</Badge>
            {index > 0 && (
              <Link to={resourceLink(resource)} className="underline underline-offset-2">
                {resource.title}
              </Link>
            )}
            {resource.year && <span className="text-muted">{resource.year}</span>}
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-3">
        {lead && (
          <ButtonLink to={resourceLink(lead)} variant="secondary">
            Open {lead.type === 'VIDEO' ? 'lecture' : 'material'}
          </ButtonLink>
        )}
        <ButtonLink to={practiceLink(item.practice)} variant="secondary">
          Practise this topic
        </ButtonLink>
        <Button variant="ghost" onClick={onDismiss}>
          Not now
        </Button>
      </div>
    </Card>
  )
}
