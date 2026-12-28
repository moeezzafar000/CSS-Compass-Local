import { Link } from 'react-router'

import type { LectureRelated } from '@/api/lectures'
import { Alert } from '@/components/ui/Alert'
import { ButtonLink } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { practiceLink } from '@/features/recommendations/links'

import { useLectureRelated } from './useLectures'

function Content({ related }: { related: LectureRelated }) {
  const { practice, practice_questions: questions } = related
  return (
    <>
      <div className="space-y-1">
        <p className="eyebrow">Notes on the same topics</p>
        {related.notes.length === 0 ? (
          <p className="text-[15px] text-muted">
            No approved notes share this lecture&apos;s topics yet.
          </p>
        ) : (
          <ul className="space-y-1 text-[15px]">
            {related.notes.map((note) => (
              <li key={note.id}>
                <Link to={`/study/materials/${note.id}`} className="underline underline-offset-2">
                  {note.title}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="space-y-2">
        <p className="eyebrow">Practice</p>
        {practice && questions > 0 ? (
          <ButtonLink to={practiceLink(practice)} variant="secondary">
            Practise these topics ({questions} {questions === 1 ? 'question' : 'questions'})
          </ButtonLink>
        ) : (
          <p className="text-[15px] text-muted">
            There are no approved practice questions for these topics yet.
          </p>
        )}
      </div>
    </>
  )
}

/** FR-075: approved notes and practice that share this lecture's subject and topic tags. */
export function RelatedPanel({ lectureId }: { lectureId: string }) {
  const query = useLectureRelated(lectureId)
  return (
    <Card className="space-y-3" aria-labelledby="related-title">
      <h2 id="related-title" className="text-xl">
        Keep learning
      </h2>
      {query.isPending && (
        <div role="status">
          <span className="sr-only">Loading…</span>
          <div className="h-20 animate-pulse rounded-lg bg-sage" />
        </div>
      )}
      {query.isError && (
        <Alert tone="warning">Related notes and practice could not be loaded just now.</Alert>
      )}
      {query.data && <Content related={query.data} />}
    </Card>
  )
}
