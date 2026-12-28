import { useEffect, useRef } from 'react'
import { Link, Navigate, useLocation, useParams } from 'react-router'

import { localPaperUrl, materialFileUrl, type MaterialDetail } from '@/api/materials'
import { Alert } from '@/components/ui/Alert'
import { buttonClass } from '@/components/ui/buttonClass'
import { Breadcrumb } from '@/features/lectures/Breadcrumb'
import { TopicLectures } from '@/features/lectures/TopicLectures'

import { recordActivity } from './activity'
import { BookmarkButton } from './BookmarkButton'
import { materialErrorMessage } from './errors'
import { formatDate, TYPE_LABEL } from './format'
import { Markdown } from './markdown'
import { headingsOf } from './markdownHeadings'
import { useMaterial } from './useMaterials'

/** The source line shown wherever content is shown (Academic/SourceAttribution). */
function SourceAttribution({ material }: { material: MaterialDetail }) {
  const { source } = material
  const parts = [
    source ? `Source: ${source.publisher}, ${source.title}` : 'Source not recorded',
    source ? `Accessed ${formatDate(source.access_date)}` : null,
    material.year ? String(material.year) : null,
    material.published_at ? `Published ${formatDate(material.published_at)}` : null,
  ].filter(Boolean)
  return (
    <p className="border-t border-[var(--accent-decorative)] py-2 text-[12px] text-muted">
      {parts.join(' · ')}
      {source?.url && source.url !== material.canonical_url && (
        <>
          {' · '}
          <a href={source.url} target="_blank" rel="noopener noreferrer" className="underline">
            Source page
          </a>
        </>
      )}
    </p>
  )
}

/**
 * FR-009 / FR-062: a book shows its author and chapters, or says they are not recorded. Other
 * types show an author only when one is recorded; nothing is guessed from the source.
 */
function BookDetails({ material }: { material: MaterialDetail }) {
  const { author, type } = material
  const chapters = material.chapters ?? []
  if (type !== 'BOOK') return author ? <p className="text-[15px] text-muted">By {author}</p> : null
  return (
    <dl className="space-y-3 text-[15px]">
      <div>
        <dt className="eyebrow">Author</dt>
        <dd>{author ?? <span className="text-muted">Author not recorded</span>}</dd>
      </div>
      <div>
        <dt className="eyebrow">Chapters</dt>
        <dd>
          {chapters.length === 0 ? (
            <span className="text-muted">Chapters not recorded</span>
          ) : (
            <ul aria-label="Chapters" className="list-disc space-y-1 pl-5">
              {chapters.map((chapter, index) => (
                <li key={index}>
                  {chapter.title}
                  {chapter.pages && <span className="text-muted"> (pages {chapter.pages})</span>}
                </li>
              ))}
            </ul>
          )}
        </dd>
      </div>
    </dl>
  )
}

function Actions({ material }: { material: MaterialDetail }) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      {material.has_file && material.downloadable && (
        <a
          href={materialFileUrl(material.id)}
          download
          onClick={() => recordActivity(material.id, 'DOWNLOADED')}
          className={buttonClass('primary')}
        >
          Download PDF
        </a>
      )}
      {material.has_file && !material.downloadable && (
        <p className="text-[15px] text-muted">
          The PDF is not cleared for download. Read the details here instead.
        </p>
      )}
      {material.local_pdf && (
        <a
          href={localPaperUrl(material.id)}
          target="_blank"
          rel="noopener noreferrer"
          className={buttonClass('primary')}
        >
          Open PDF
        </a>
      )}
      {material.canonical_url && (
        <a
          href={material.canonical_url}
          target="_blank"
          rel="noopener noreferrer"
          className={buttonClass('secondary')}
        >
          {material.canonical_url.startsWith('https://search.worldcat.org/')
            ? 'Find in a library'
            : material.type === 'PAPER'
              ? 'Open paper online'
              : material.type === 'BOOK'
                ? /openstax|gutenberg|openlogicproject/.test(material.canonical_url)
                  ? 'Read online'
                  : 'Visit book page'
                : 'Open the original'}
        </a>
      )}
    </div>
  )
}

function Contents({ markdown }: { markdown: string }) {
  const headings = headingsOf(markdown)
  if (headings.length === 0) return null
  return (
    <nav aria-label="On this page" className="hidden w-[220px] shrink-0 space-y-2.5 lg:block">
      <p className="eyebrow">On this page</p>
      <ul className="space-y-1">
        {headings.map((heading) => (
          <li key={heading.id} className="border-l border-line py-1.5 pl-3 text-[15px] text-muted">
            <a href={`#${heading.id}`} className="hover:text-heading">
              {heading.text}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  )
}

/** LIB-06: the reading page. Lectures open in the lecture player instead. */
export function MaterialPage() {
  const { materialId = '' } = useParams()
  const { from, citedText } = useLocation().state ?? {}
  const query = useMaterial(materialId)
  const material = query.data

  // API-41: one OPENED per visit. The ref stops a refetch or StrictMode's second effect run
  // from recording the same visit twice.
  const recorded = useRef<string | null>(null)
  // A lecture is redirected to its own page, which records the open, so it is not counted twice.
  const openedId = material?.type === 'VIDEO' ? undefined : material?.id
  useEffect(() => {
    if (!openedId || recorded.current === openedId) return
    recorded.current = openedId
    recordActivity(openedId, 'OPENED')
  }, [openedId])

  if (material?.type === 'VIDEO') return <Navigate to={`/lectures/${material.id}`} replace />

  return (
    <div className="min-h-screen bg-canvas">
      <div className="flex h-16 items-center justify-between gap-4 border-b border-line px-6 md:px-8">
        <Link
          to={typeof from === 'string' && from.startsWith('/study') ? from : '/study'}
          className="text-[15px] font-medium text-heading"
        >
          ← {from?.startsWith('/study/past-papers') ? 'Past papers' : 'Library'}
        </Link>
        <span className="hidden text-[13px] text-muted sm:block">
          {material ? `${material.subject_name ?? ''} · ${TYPE_LABEL[material.type]}` : ''}
        </span>
        {material ? (
          <BookmarkButton id={material.id} title={material.title} saved={material.bookmarked} />
        ) : (
          <span />
        )}
      </div>
      <main className="mx-auto flex max-w-[1100px] justify-center gap-20 px-6 pt-14 pb-24 md:px-10">
        {material?.body_markdown && <Contents markdown={material.body_markdown} />}
        <article className="w-full max-w-[720px] space-y-6">
          {query.isPending && (
            <div role="status">
              <span className="sr-only">Loading…</span>
              <div className="h-64 animate-pulse rounded-lg bg-sage" />
            </div>
          )}
          {query.isError && <Alert tone="error">{materialErrorMessage(query.error)}</Alert>}
          {material && (
            <>
              <Breadcrumb
                crumbs={[
                  { label: 'Study', to: '/study' },
                  {
                    label: material.subject_name ?? 'Subject',
                    to: `/study/subjects/${material.subject_id}`,
                  },
                  { label: material.topic_names[0] ?? TYPE_LABEL[material.type] },
                ]}
              />
              <h1>{material.title}</h1>
              <Actions material={material} />
              <BookDetails material={material} />
              {typeof citedText === 'string' && citedText && (
                <aside className="rounded-lg border-l-4 border-action bg-sage p-4">
                  <p className="eyebrow">Assistant citation</p>
                  {material.body_markdown?.includes(citedText) ? (
                    <blockquote className="mt-2 whitespace-pre-line">{citedText}</blockquote>
                  ) : (
                    <p>The reading has changed. Ask again to check the latest wording.</p>
                  )}
                </aside>
              )}
              <SourceAttribution material={material} />
              {material.body_markdown && <Markdown source={material.body_markdown} />}

              {material.topic_names.length > 1 && (
                <p className="text-[13px] text-muted">Topics: {material.topic_names.join(' · ')}</p>
              )}
              {/* FR-075: lectures that share this note's subject and main topic tag. */}
              {material.topic_ids[0] && (
                <TopicLectures
                  subjectId={material.subject_id}
                  topicId={material.topic_ids[0]}
                  heading="Related lectures"
                />
              )}
            </>
          )}
        </article>
      </main>
    </div>
  )
}
