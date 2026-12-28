import { useEffect, useRef } from 'react'
import { useParams } from 'react-router'

import type { Lecture } from '@/api/lectures'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { Button, ButtonLink } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'

import { recordActivity } from '@/features/materials/activity'

import { Breadcrumb } from './Breadcrumb'
import { lectureErrorMessage } from './errors'
import { embedUrl, minutes, watchUrl } from './format'
import { RelatedPanel } from './RelatedPanel'
import { useLecture } from './useLectures'

function Facts({ lecture }: { lecture: Lecture }) {
  const rows: [string, string | null][] = [
    ['Subject', lecture.subject_name],
    ['Topics', lecture.topic_names.length ? lecture.topic_names.join(', ') : null],
    ['Length', minutes(lecture.duration_min)],
    ['Channel', lecture.channel],
  ]
  return (
    <Card className="space-y-3">
      <p className="eyebrow">About this lecture</p>
      <dl className="space-y-3">
        {rows
          .filter((row): row is [string, string] => row[1] !== null)
          .map(([name, value]) => (
            <div key={name}>
              <dt className="text-[13px] text-muted">{name}</dt>
              <dd className="text-ink">{value}</dd>
            </div>
          ))}
      </dl>
    </Card>
  )
}

function Stage({ lecture }: { lecture: Lecture }) {
  if (lecture.youtube_video_id === null) {
    return (
      <Alert tone="warning">
        This lecture&apos;s link is not a YouTube video, so it cannot be played here. Ask an
        administrator to check the link.
      </Alert>
    )
  }
  return (
    <div className="aspect-video w-full overflow-hidden rounded-md bg-[#183d32]">
      <iframe
        title={`Lecture video: ${lecture.title}`}
        src={embedUrl(lecture.youtube_video_id)}
        className="h-full w-full border-0"
        allow="encrypted-media; picture-in-picture; fullscreen"
        allowFullScreen
        referrerPolicy="strict-origin-when-cross-origin"
        loading="lazy"
      />
    </div>
  )
}

/** VID-02: the lecture in YouTube's own player. Nothing is downloaded or stored by this app. */
export function LecturePlayerPage() {
  const { lectureId = '' } = useParams()
  const { data, error, isPending, refetch } = useLecture(lectureId)

  // API-41: one OPENED per visit, like a note (FR-004). The ref stops a refetch or StrictMode's
  // second effect run from recording the same visit twice.
  const recorded = useRef<string | null>(null)
  const openedId = data?.id
  useEffect(() => {
    if (!openedId || recorded.current === openedId) return
    recorded.current = openedId
    recordActivity(openedId, 'OPENED')
  }, [openedId])

  return (
    <AppShell>
      <Breadcrumb
        crumbs={[
          { label: 'Library' },
          { label: 'Lectures', to: '/lectures' },
          { label: data?.title ?? 'Lecture' },
        ]}
      />
      {isPending && (
        <div role="status">
          <span className="sr-only">Loading…</span>
          <div className="aspect-video animate-pulse rounded-md bg-sage" />
        </div>
      )}
      {error && (
        <div className="space-y-2">
          <Alert tone="error">{lectureErrorMessage(error)}</Alert>
          <div className="flex gap-3">
            <Button variant="secondary" onClick={() => void refetch()}>
              Retry
            </Button>
            <ButtonLink to="/lectures" variant="ghost">
              Back to lectures
            </ButtonLink>
          </div>
        </div>
      )}
      {data && (
        <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="space-y-4">
            <h1>{data.title}</h1>
            <p className="text-[13px] text-muted">
              {[data.subject_name, ...data.topic_names, minutes(data.duration_min)]
                .filter(Boolean)
                .join(' · ')}
            </p>
            {data.youtube_video_id !== null && (
              <a
                href={watchUrl(data.youtube_video_id)}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-block font-medium text-action underline underline-offset-2"
              >
                Watch on YouTube
              </a>
            )}
            <Stage lecture={data} />
            <p className="text-sm text-muted">
              If playback is blocked here, use the YouTube link above.
            </p>
            <p className="border-t border-brass pt-2 text-xs text-muted">
              {data.channel ? `Channel: ${data.channel}. ` : ''}Played from YouTube. This app links
              to the video and never stores or downloads it.
            </p>
          </div>
          <aside aria-label="Lecture details" className="space-y-4">
            <Facts lecture={data} />
            <RelatedPanel lectureId={data.id} />
          </aside>
        </div>
      )}
    </AppShell>
  )
}
