import { Link } from 'react-router'

import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'

import { lectureErrorMessage } from './errors'
import { detailLine, watchUrl } from './format'
import { useLectureList } from './useLectures'

/**
 * FR-074: the published lectures for one topic (or a whole subject), each opening its own page
 * and the original YouTube video. Drafts and withdrawn lectures never come from the server.
 */
export function TopicLectures({
  subjectId,
  topicId,
  heading = 'Lectures for this topic',
}: {
  subjectId?: string
  topicId?: string
  heading?: string
}) {
  const list = useLectureList({ subject_id: subjectId, topic_id: topicId })
  return (
    <Card className="space-y-3" aria-label={heading}>
      <h2>{heading}</h2>
      {list.isPending && (
        <div role="status">
          <span className="sr-only">Loading…</span>
          <div className="h-20 animate-pulse rounded-lg bg-sage" />
        </div>
      )}
      {list.isError && (
        <div className="space-y-2">
          <Alert tone="error">{lectureErrorMessage(list.error)}</Alert>
          <Button variant="secondary" onClick={() => void list.refetch()}>
            Retry
          </Button>
        </div>
      )}
      {list.data && list.data.items.length === 0 && (
        <p className="text-muted">No approved lectures here yet.</p>
      )}
      {list.data && list.data.items.length > 0 && (
        <ul className="divide-y divide-line">
          {list.data.items.map((lecture) => (
            <li key={lecture.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3">
              <div className="min-w-0 flex-1">
                <Link
                  to={`/lectures/${lecture.id}`}
                  className="font-medium text-heading underline underline-offset-2"
                >
                  {lecture.title}
                </Link>
                <p className="text-[13px] text-muted">
                  {[detailLine(lecture), lecture.channel].filter(Boolean).join(' · ')}
                </p>
              </div>
              {lecture.youtube_video_id !== null ? (
                <a
                  href={watchUrl(lecture.youtube_video_id)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-[15px] font-medium text-action underline underline-offset-2"
                >
                  Watch on YouTube
                </a>
              ) : (
                <span className="text-[13px] text-muted">The link cannot be played</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {list.data && list.data.total > list.data.items.length && (
        <p className="text-[15px]">
          <Link
            to={`/lectures${subjectId ? `?subject=${subjectId}` : ''}`}
            className="font-semibold underline"
          >
            See all {list.data.total} lectures
          </Link>
        </p>
      )}
    </Card>
  )
}
