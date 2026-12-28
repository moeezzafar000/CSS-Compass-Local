import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'

import { getRecommendationRecord, type RecordedItem } from '@/api/recommendations'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { Badge } from '@/components/ui/Badge'
import { ButtonLink } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { label as titleCase } from '@/features/admin/format'
import { Failed, Loading } from '@/features/progress/LoadStates'

import { RecordedConceptReviews } from './ConceptReviews'
import { practiceLink, resourceLink } from './links'
import { resourceNote, when } from './recordText'
import { whyText } from './whyText'

function RecordedCard({ item }: { item: RecordedItem }) {
  const where = [item.subject_name, item.topic_name].filter(Boolean).join(' · ')
  return (
    <Card className="space-y-3">
      <div className="flex items-center gap-3">
        <span className="font-serif text-xl text-muted">{item.position}.</span>
        <h3 className="flex-1">{item.topic_name ?? 'Suggested topic'}</h3>
        <Badge>{titleCase(item.reason)}</Badge>
      </div>
      {where && <p className="text-[13px] text-muted">{where}</p>}
      <p>Why: {whyText(item)}</p>
      {item.evidence.length > 0 && (
        <p className="text-[13px] text-muted">
          Counted {item.evidence.length} marked {item.evidence.length === 1 ? 'answer' : 'answers'}{' '}
          from your attempts.
        </p>
      )}
      <ul className="space-y-1 text-[15px]">
        {item.resources.map((resource) => {
          const note = resourceNote(resource)
          return (
            <li key={resource.resource_id} className="flex flex-wrap items-center gap-2">
              <Badge>{titleCase(resource.type)}</Badge>
              {resource.available && resource.title ? (
                <Link
                  to={resourceLink({ id: resource.resource_id, type: resource.type })}
                  className="underline underline-offset-2"
                >
                  {resource.title}
                </Link>
              ) : (
                <span className="text-muted">Study material</span>
              )}
              {note && <span className="text-sm text-muted">{note}</span>}
            </li>
          )
        })}
      </ul>
      <ButtonLink to={practiceLink(item.practice)} variant="secondary">
        Practise this topic
      </ButtonLink>
    </Card>
  )
}

/** A1.19 (FR-064): one stored recommendation, explained as it was made. */
export function RecommendationRecordPage() {
  const { recordId = '' } = useParams()
  const query = useQuery({
    queryKey: ['me', 'recommendation-record', recordId],
    queryFn: ({ signal }) => getRecommendationRecord(recordId, signal),
  })
  const record = query.data
  return (
    <AppShell width="max-w-4xl">
      <PageHeader
        overline="Progress"
        title={record ? `Suggestions of ${when(record.created_at)}` : 'Saved suggestions'}
        description="This is what was suggested and why, as it was calculated then. Your later practice does not change it."
      />
      {query.isPending && <Loading />}
      {query.isError && <Failed error={query.error} onRetry={() => query.refetch()} />}
      {record && (
        <div className="space-y-4">
          <Alert tone="info">{record.message}</Alert>
          {record.items.map((item) => (
            <RecordedCard key={item.topic_id} item={item} />
          ))}
          <RecordedConceptReviews reviews={record.concept_reviews ?? []} />
          <Link to="/recommendations/records" className="underline underline-offset-2">
            Back to earlier suggestions
          </Link>
        </div>
      )}
    </AppShell>
  )
}
