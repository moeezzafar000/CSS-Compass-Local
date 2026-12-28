import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { apiGet, API_BASE } from '@/api/client'
import { AppShell } from '@/components/layout/AppShell'
import { PageHeader } from '@/components/ui/PageHeader'
import catalogue from './syllabus.json'

export function SyllabusPage() {
  const [params] = useSearchParams()
  const [term, setTerm] = useState('')
  const alternative = params.get('paper') === 'alternative'
  const files = useQuery({
    queryKey: ['reading-files'],
    queryFn: ({ signal }) => apiGet<string[]>('/reading-files', { signal }),
  })
  const url = (key: string, online: string) =>
    files.data?.includes(key) ? API_BASE + '/reading-files/' + key : online
  const pdf = url('syllabus', catalogue.url)
  const rows = catalogue.index.filter((s) =>
    s.name.toLowerCase().includes(term.trim().toLowerCase()),
  )
  return (
    <AppShell>
      <PageHeader
        overline="Academic library"
        title={alternative ? 'Comparative Study of Major Religions' : 'FPSC syllabus'}
        description={
          alternative
            ? 'Alternative to Islamic Studies for non-Muslim candidates.'
            : 'Revised CSS syllabus for CE-2016 onwards. Select a subject to open its section in the PDF.'
        }
      />
      <div className="flex flex-wrap gap-4 text-sm font-medium underline underline-offset-4">
        <Link to="/study">Academic library</Link>
        <Link to={alternative ? '/study/syllabus' : '/study/syllabus?paper=alternative'}>
          {alternative ? 'All syllabus subjects' : 'Alternative paper and reading list'}
        </Link>
        <a target="_blank" rel="noopener noreferrer" href={catalogue.url}>
          FPSC publication ↗
        </a>
      </div>
      {alternative ? (
        <>
          <section className="panel space-y-4">
            <a
              className="line-link"
              href={pdf + '#page=23'}
              target="_blank"
              rel="noopener noreferrer"
            >
              Syllabus and suggested readings · pp. 20–22
            </a>
            <h2>Past papers</h2>
            <p className="text-sm text-muted">
              Archive copies have not been verified against FPSC originals.
            </p>
            <div className="grid gap-x-6 sm:grid-cols-2">
              {catalogue.papers.map((p) => (
                <a
                  key={p.year}
                  href={url(p.year, p.url)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="line-link"
                >
                  {p.year} · {p.official ? 'FPSC' : 'External archive'}{' '}
                  {files.data?.includes(p.year) ? ' · Local PDF' : ''}
                </a>
              ))}
            </div>
          </section>
          <section className="panel">
            <h2>FPSC suggested reading</h2>
            <p className="text-sm text-muted">
              Select a title to look for library holdings on WorldCat.
            </p>
            {catalogue.books.map((b) => (
              <a
                key={b.title}
                href={
                  'https://search.worldcat.org/search?q=' +
                  encodeURIComponent(b.title + ' ' + b.author)
                }
                target="_blank"
                rel="noopener noreferrer"
                className="line-link"
              >
                <span>
                  {b.title}
                  <span className="block text-sm font-normal text-muted">{b.author}</span>
                </span>
              </a>
            ))}
          </section>
        </>
      ) : (
        <section className="panel space-y-4">
          <input
            type="search"
            aria-label="Find a syllabus subject"
            className="w-full rounded-lg border border-line bg-surface px-4 py-3"
            placeholder="Find a subject"
            value={term}
            onChange={(e) => setTerm(e.target.value)}
          />
          <p className="text-sm text-muted">
            {rows.length} sections · Printed page numbers ·{' '}
            {files.data?.includes('syllabus') ? 'Local PDF' : 'FPSC website'}
          </p>
          <div className="grid gap-x-8 md:grid-cols-2">
            {rows.map((s) => (
              <a
                className="line-link"
                key={s.page}
                target="_blank"
                rel="noopener noreferrer"
                href={pdf + '#page=' + s.page}
              >
                <span className="flex-1">{s.name}</span>
                <span className="text-sm text-muted tabular-nums">{s.pages}</span>
              </a>
            ))}
          </div>
        </section>
      )}
    </AppShell>
  )
}
