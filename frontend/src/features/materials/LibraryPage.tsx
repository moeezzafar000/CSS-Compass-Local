import { Link, useNavigate } from 'react-router'

import type { Subject } from '@/api/materials'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'

import { materialErrorMessage } from './errors'
import { SearchBox } from './SearchBox'
import { useBookmarkList, useSubjects } from './useMaterials'

function countLine(subject: Subject): string {
  const n = subject.available_content_count
  if (n === 0) return 'Content in preparation'
  return `${n} approved ${n === 1 ? 'item' : 'items'}`
}

function SubjectRow({ subject }: { subject: Subject }) {
  return (
    <li className="border-b border-line">
      <Link
        to={`/study/subjects/${subject.id}`}
        className="flex items-center gap-6 py-5 hover:bg-sage/40"
      >
        <span className="min-w-0 flex-1 space-y-1.5">
          <span className="eyebrow block">
            {subject.group === 'COMPULSORY' ? 'Compulsory subject' : 'Optional subject'}
          </span>
          <span className="block font-serif text-[22px] leading-[30px] font-medium text-heading">
            {subject.name}
          </span>
          <span className="block text-[13px] text-muted">{countLine(subject)}</span>
        </span>
        <span aria-hidden="true" className="text-muted">
          ›
        </span>
      </Link>
    </li>
  )
}

function Section({ title, subjects }: { title: string; subjects: Subject[] }) {
  if (subjects.length === 0) return null
  return (
    <section aria-label={title} className="space-y-2">
      <h2>{title}</h2>
      <ul>
        {subjects.map((subject) => (
          <SubjectRow key={subject.id} subject={subject} />
        ))}
      </ul>
    </section>
  )
}

function Collection({ to, title, text }: { to: string; title: string; text: string }) {
  return (
    <Link
      to={to}
      className="flex items-center gap-3 rounded-md border border-line bg-surface p-4 hover:border-edge"
    >
      <span className="min-w-0 flex-1">
        <span className="block text-[15px] font-medium text-ink">{title}</span>
        <span className="block text-[13px] text-muted">{text}</span>
      </span>
      <span aria-hidden="true" className="text-muted">
        ›
      </span>
    </Link>
  )
}

function BookmarkPreview() {
  const bookmarks = useBookmarkList(1, 3)
  const items = bookmarks.data?.items ?? []
  return (
    <section aria-label="Your bookmarks" className="space-y-3">
      <p className="eyebrow">Your bookmarks</p>
      {bookmarks.isError && <p className="text-[13px] text-muted">Bookmarks could not load.</p>}
      {bookmarks.data && items.length === 0 && (
        <p className="text-[15px] text-muted">Nothing saved yet. Use Save on any item.</p>
      )}
      <ul>
        {items.map((card) => (
          <li key={card.id} className="border-b border-line py-2.5 text-[15px]">
            <Link
              to={card.type === 'VIDEO' ? `/lectures/${card.id}` : `/study/materials/${card.id}`}
              className="hover:underline"
            >
              {card.title}
            </Link>
          </li>
        ))}
      </ul>
      <Link to="/study/bookmarks" className="inline-block text-[15px] font-semibold text-heading">
        All bookmarks →
      </Link>
    </section>
  )
}

/** LIB-01: subjects with honest counts, search, bookmarks and the other collections. */
export function LibraryPage() {
  const navigate = useNavigate()
  const subjects = useSubjects()
  const all = subjects.data ?? []

  return (
    <AppShell>
      <PageHeader
        overline="Study"
        title="Academic library"
        description="Explore the FPSC syllabus, notes, articles, past papers and book references."
      />
      <div className="flex flex-col gap-12 lg:flex-row">
        <div className="min-w-0 flex-1 space-y-8">
          <SearchBox
            helper="Searches titles and the text of notes. Results include notes, past papers and references."
            onSearch={(q) => navigate(`/study/search?q=${encodeURIComponent(q)}`)}
          />
          {subjects.isPending && (
            <div role="status">
              <span className="sr-only">Loading…</span>
              <div className="h-64 animate-pulse rounded-lg bg-sage" />
            </div>
          )}
          {subjects.isError && (
            <div className="space-y-2">
              <Alert tone="error">{materialErrorMessage(subjects.error)}</Alert>
              <Button variant="secondary" onClick={() => void subjects.refetch()}>
                Retry
              </Button>
            </div>
          )}
          {subjects.data && all.length === 0 && (
            <p className="text-muted">No subjects have been set up yet.</p>
          )}
          <Section
            title="Compulsory subjects"
            subjects={all.filter((s) => s.group === 'COMPULSORY')}
          />
          <Section title="Optional subjects" subjects={all.filter((s) => s.group === 'OPTIONAL')} />
        </div>
        <aside className="w-full shrink-0 space-y-8 lg:w-[360px]">
          <BookmarkPreview />
          <section aria-label="Collections" className="space-y-3">
            <p className="eyebrow">Collections</p>
            <Collection
              to="/study/syllabus"
              title="FPSC syllabus"
              text="Subject index, page links and the alternative paper"
            />
            <Collection
              to="/study/search?type=ARTICLE"
              title="Articles and reports"
              text="Primary sources, policy documents and learning resources"
            />
            <Collection to="/study/past-papers" title="Past papers" text="By subject and year" />
            <Collection
              to="/study/books"
              title="Books and references"
              text="Recommended readings with publisher and edition"
            />
            <Collection to="/lectures" title="Lectures" text="Short recorded lectures" />
            <Collection
              to="/current-affairs"
              title="Current affairs"
              text="Reviewed news summaries"
            />
          </section>
        </aside>
      </div>
    </AppShell>
  )
}
