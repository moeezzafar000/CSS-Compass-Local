import { Link } from 'react-router'

import type { ConceptReview, RecordedConceptReview } from '@/api/recommendations'
import { Badge } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { label as titleCase } from '@/features/admin/format'

import { resourceLink } from './links'
import { resourceNote, when } from './recordText'

export const REVIEW_INTRO =
  'Key points the checker did not find in your latest written answer to a question, with the notes that cover them. This is advisory feedback, not a mark, and it does not change the suggestions above.'

const NO_NOTE = 'No approved note covers this point yet.'

/** D40 "Review this concept": one card per point not detected (M05 -> M04). */
export function ConceptReviewCard({ review }: { review: ConceptReview }) {
  return (
    <Card className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <Badge tone="neutral">Not detected</Badge>
        <h3 className="flex-1">{review.resources[0]?.title ?? 'Review your argument'}</h3>
      </div>
      <p className="text-[13px] text-muted">
        {[review.subject_name, `answered ${when(review.answered_at)}`].filter(Boolean).join(' · ')}
      </p>
      {review.question_prompt && <p className="text-[15px]">Question: {review.question_prompt}</p>}
      <p className="text-sm font-medium">
        Revisit the question, add one supported point and compare your revision with the feedback.
      </p>
      <p className="text-[14px] text-muted">{review.message}</p>
      {review.resources.length > 0 ? (
        <ul className="space-y-1 text-[15px]">
          {review.resources.map((resource) => (
            <li key={resource.id} className="flex flex-wrap items-center gap-2">
              <Badge>{titleCase(resource.type)}</Badge>
              <Link to={resourceLink(resource)} className="underline underline-offset-2">
                Review this concept: {resource.title}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[14px] text-muted">{NO_NOTE}</p>
      )}
      <Link
        to={`/practice/attempts/${review.attempt_id}`}
        className="text-[14px] underline underline-offset-2"
      >
        See the feedback on this answer
      </Link>
    </Card>
  )
}

export function ConceptReviewList({ reviews }: { reviews: ConceptReview[] }) {
  if (reviews.length === 0) return null
  return (
    <section className="space-y-4" aria-labelledby="concept-reviews">
      <h2 id="concept-reviews">Review these concepts</h2>
      <p className="text-[14px] text-muted">{REVIEW_INTRO}</p>
      {reviews.map((review, i) => (
        <ConceptReviewCard key={`${review.question_id}-${i}`} review={review} />
      ))}
    </section>
  )
}

/** The same suggestions in a stored record (A1.19): notes are checked as they are now. */
export function RecordedConceptReviews({ reviews }: { reviews: RecordedConceptReview[] }) {
  if (reviews.length === 0) return null
  return (
    <section className="space-y-4" aria-labelledby="recorded-concept-reviews">
      <h2 id="recorded-concept-reviews">Concepts to review</h2>
      {reviews.map((review) => (
        <Card key={review.position} className="space-y-2">
          <div className="flex flex-wrap items-center gap-3">
            <Badge tone="neutral">Not detected</Badge>
            <h3 className="flex-1">{review.resources[0]?.title ?? 'Review your argument'}</h3>
          </div>
          {review.subject_name && <p className="text-[13px] text-muted">{review.subject_name}</p>}
          {review.resources.length === 0 && <p className="text-[14px] text-muted">{NO_NOTE}</p>}
          <ul className="space-y-1 text-[15px]">
            {review.resources.map((resource) => {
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
        </Card>
      ))}
    </section>
  )
}
