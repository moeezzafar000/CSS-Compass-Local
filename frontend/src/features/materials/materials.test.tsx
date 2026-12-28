import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { MaterialDetail, ResourceCard, Subject } from '@/api/materials'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

import { Markdown } from './markdown'

afterEach(() => vi.unstubAllGlobals())

const PA = 'a'.repeat(24)
const ESSAY = 'b'.repeat(24)
const SUBJECTS: Subject[] = [
  {
    id: PA,
    code: 'PA',
    name: 'Pakistan Affairs',
    group: 'COMPULSORY',
    syllabus_version: '2026',
    available_content_count: 4,
    display_order: 1,
  },
  {
    id: ESSAY,
    code: 'ES',
    name: 'English Essay',
    group: 'COMPULSORY',
    syllabus_version: '2026',
    available_content_count: 0,
    display_order: 2,
  },
]
const SOURCE = {
  id: 's1',
  publisher: 'CSS Compass AI team',
  title: 'Team notes',
  url: null,
  access_date: '2026-12-06T00:00:00Z',
  source_kind: 'TEAM_AUTHORED' as const,
}
const NOTE: ResourceCard = {
  id: 'r1',
  type: 'NOTE',
  title: 'Constitution notes',
  subject_id: PA,
  topic_ids: ['t1'],
  year: null,
  source: SOURCE,
  has_file: false,
  bookmarked: false,
}
const PAPER: ResourceCard = { ...NOTE, id: 'r2', type: 'PAPER', title: 'Paper 2024', year: 2024 }
const DETAIL: MaterialDetail = {
  ...NOTE,
  body_markdown: '# Constitution notes\n\nIntro text.\n\n## Drafting\n\nThe draft **was** done.',
  video_url: null,
  canonical_url: null,
  downloadable: false,
  revision: 2,
  published_at: '2026-12-06T00:00:00Z',
  subject_name: 'Pakistan Affairs',
  topic_names: ['Constitutional development'],
}

const page = (items: ResourceCard[], total = items.length) => ({
  items,
  page: 1,
  page_size: 20,
  total,
})
const me = () => json(ME)
const subjects = () => json({ items: SUBJECTS })
const bookmarks3 = 'GET /me/bookmarks?page=1&page_size=3'

describe('LibraryPage', () => {
  it('lists subjects with honest counts and the bookmark preview', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [bookmarks3]: () => json(page([{ ...NOTE, bookmarked: true }])),
    })
    renderApp('/study')
    const row = await screen.findByRole('link', { name: /Pakistan Affairs/ })
    expect(row).toHaveTextContent('4 approved items')
    expect(screen.getByRole('link', { name: /English Essay/ })).toHaveTextContent(
      'Content in preparation',
    )
    expect(await screen.findByRole('link', { name: 'Constitution notes' })).toHaveAttribute(
      'href',
      '/study/materials/r1',
    )
    const collections = screen.getByRole('region', { name: 'Collections' })
    expect(within(collections).getByRole('link', { name: /Lectures/ })).toHaveAttribute(
      'href',
      '/lectures',
    )
  })

  it('searches from the library', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [bookmarks3]: () => json(page([])),
      'GET /materials?q=water&page=1&page_size=20': () => json(page([PAPER])),
    })
    const user = userEvent.setup()
    renderApp('/study')
    const box = await screen.findByLabelText('Search the library')
    expect(box).toHaveAttribute('placeholder', 'Search titles and note text')
    expect(screen.getByText(/Searches titles and the text of notes/)).toBeInTheDocument()
    await user.type(box, 'water{Enter}')
    expect(await screen.findByText(/1 result from approved material only/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Paper 2024' })).toBeInTheDocument()
  })

  it('asks to try again while the search index is being built (A1.17)', async () => {
    mockApi({
      'GET /me': me,
      'GET /materials?q=water&page=1&page_size=20': () =>
        apiError(503, 'DEPENDENCY_UNAVAILABLE', 'Search is being prepared. Try again in a moment.'),
    })
    renderApp('/study/search?q=water')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })

  it('says so when the library cannot load', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': () => apiError(503, 'DEPENDENCY_UNAVAILABLE', 'down'),
      [bookmarks3]: () => json(page([])),
    })
    renderApp('/study')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  })
})

describe('SubjectPage', () => {
  it('shows topics, then the past papers tab', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [`GET /topics?subject_id=${PA}`]: () =>
        json({
          items: [
            {
              id: 't1',
              subject_id: PA,
              parent_id: null,
              code: 'T1',
              name: 'Constitutional development',
              available_content_count: 3,
            },
          ],
        }),
      [`GET /materials?subject_id=${PA}&type=PAPER&page=1&page_size=20`]: () => json(page([PAPER])),
    })
    const user = userEvent.setup()
    renderApp(`/study/subjects/${PA}`)
    const topic = await screen.findByRole('link', { name: /Constitutional development/ })
    expect(topic).toHaveAttribute('href', `/study/search?subject=${PA}&topic=t1`)
    await user.click(screen.getByRole('tab', { name: 'Past papers' }))
    expect(await screen.findByRole('link', { name: 'Paper 2024' })).toBeInTheDocument()
  })
})

describe('bookmarks', () => {
  it('saves a resource from a list and refreshes the state', async () => {
    let saved = false
    const fetchMock = mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
      [`GET /materials?type=PAPER&page=1&page_size=20`]: () =>
        json(page([{ ...PAPER, bookmarked: saved }])),
      'PUT /me/bookmarks/r2': () => {
        saved = true
        return json({ resource_id: 'r2', bookmarked: true, created_at: '2026-12-07T00:00:00Z' })
      },
    })
    const user = userEvent.setup()
    renderApp('/study/past-papers')
    await user.click(await screen.findByRole('button', { name: 'Bookmark: Paper 2024' }))
    const button = await screen.findByRole('button', { name: 'Remove bookmark: Paper 2024' })
    expect(button).toHaveAttribute('aria-pressed', 'true')
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === 'PUT')).toHaveLength(1)
  })

  it('filters past papers by subject, topic and year, and says when nothing matches', async () => {
    const topic = {
      id: 't1',
      subject_id: PA,
      parent_id: null,
      code: 'PA-01',
      name: 'Freedom movement',
      available_content_count: 1,
    }
    const fetchMock = mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [`GET /topics?subject_id=${PA}`]: () => json({ items: [topic] }),
      'GET /materials?type=PAPER&page=1&page_size=20': () => json(page([PAPER])),
      [`GET /materials?type=PAPER&subject_id=${PA}&topic_id=t1&year=2024&page=1&page_size=20`]:
        () => json(page([PAPER])),
      [`GET /materials?type=PAPER&subject_id=${PA}&topic_id=t1&year=2016&page=1&page_size=20`]:
        () => json(page([])),
    })
    const user = userEvent.setup()
    renderApp('/study/past-papers')

    expect(await screen.findByLabelText('Topic')).toBeDisabled()
    await user.selectOptions(await screen.findByLabelText('Subject'), PA)
    await user.selectOptions(await screen.findByLabelText('Topic'), 't1')
    await user.selectOptions(screen.getByLabelText('Year'), '2024')
    await user.click(screen.getByRole('button', { name: 'Apply filters' }))
    expect(await screen.findByRole('link', { name: 'Paper 2024' })).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Year'), '2016')
    await user.click(screen.getByRole('button', { name: 'Apply filters' }))
    expect(await screen.findByText('No past papers match these filters.')).toBeInTheDocument()
    const urls = fetchMock.mock.calls.map(([url]) => String(url))
    expect(urls.some((url) => url.includes('topic_id=t1') && url.includes('year=2024'))).toBe(true)
  })

  it('shows a book with its author, chapters and source link (FR-009)', async () => {
    const book = {
      ...DETAIL,
      type: 'BOOK' as const,
      title: 'Synthetic reading',
      author: 'Synthetic Author',
      chapters: [{ title: 'The first chapter', pages: '1-20' }, { title: 'The second chapter' }],
      source: { ...SOURCE, url: 'https://example.test/official' },
      canonical_url: 'https://example.test/original',
    }
    mockApi({ 'GET /me': me, 'GET /materials/r1': () => json(book) })
    renderApp('/study/materials/r1')
    expect(await screen.findByText('Synthetic Author')).toBeVisible()
    const chapters = screen.getByRole('list', { name: 'Chapters' })
    expect(within(chapters).getAllByRole('listitem')).toHaveLength(2)
    expect(chapters).toHaveTextContent('The first chapter (pages 1-20)')
    expect(within(chapters).getAllByRole('listitem')[1]).toHaveTextContent(/^The second chapter$/)
    expect(screen.getByRole('link', { name: 'Source page' })).toHaveAttribute(
      'href',
      'https://example.test/official',
    )
    expect(screen.queryByText('Author not recorded')).not.toBeInTheDocument()
  })

  it('says a book has no author or chapters recorded instead of guessing', async () => {
    mockApi({
      'GET /me': me,
      'GET /materials/r1': () => json({ ...DETAIL, type: 'BOOK', author: null }),
    })
    renderApp('/study/materials/r1')
    expect(await screen.findByText('Author not recorded')).toBeVisible()
    expect(screen.getByText('Chapters not recorded')).toBeVisible()
    expect(screen.queryByRole('list', { name: 'Chapters' })).not.toBeInTheDocument()
  })

  it('shows an author on another type only when one is recorded', async () => {
    mockApi({
      'GET /me': me,
      'GET /materials/r1': () => json({ ...DETAIL, author: 'A. Writer' }),
      'GET /materials/r2': () => json({ ...DETAIL, id: 'r2' }),
    })
    const { unmount } = renderApp('/study/materials/r1')
    expect(await screen.findByText('By A. Writer')).toBeVisible()
    unmount()
    renderApp('/study/materials/r2')
    await screen.findByRole('heading', { level: 1, name: 'Constitution notes' })
    expect(screen.queryByText(/not recorded/)).not.toBeInTheDocument()
    expect(screen.queryByText(/^By /)).not.toBeInTheDocument()
  })

  it('lists books with their author and filters them by subject and topic (FR-062)', async () => {
    const topic = {
      id: 't1',
      subject_id: PA,
      parent_id: null,
      code: 'PA-01',
      name: 'Freedom movement',
      available_content_count: 1,
    }
    const BOOK: ResourceCard = {
      ...NOTE,
      id: 'b1',
      type: 'BOOK',
      title: 'A book',
      author: 'Syn Author',
    }
    const fetchMock = mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      [`GET /topics?subject_id=${PA}`]: () => json({ items: [topic] }),
      'GET /materials?type=BOOK&page=1&page_size=20': () => json(page([BOOK])),
      [`GET /materials?type=BOOK&subject_id=${PA}&page=1&page_size=20`]: () => json(page([BOOK])),
      [`GET /materials?type=BOOK&subject_id=${PA}&topic_id=t1&page=1&page_size=20`]: () =>
        json(page([])),
    })
    const user = userEvent.setup()
    renderApp('/study/books')
    expect(await screen.findByText(/Book · Syn Author/)).toBeVisible()
    expect(screen.queryByLabelText('Topic')).not.toBeInTheDocument()

    await user.click(await screen.findByRole('tab', { name: 'Pakistan Affairs' }))
    await user.selectOptions(await screen.findByLabelText('Topic'), 't1')
    expect(
      await screen.findByText(
        'No books match these filters. Try another subject or clear the search.',
      ),
    ).toBeVisible()
    const urls = fetchMock.mock.calls.map(([url]) => String(url))
    expect(urls.some((url) => url.includes('type=BOOK') && url.includes('topic_id=t1'))).toBe(true)
  })

  it('lists saved items and filters by type', async () => {
    const lecture: ResourceCard = { ...NOTE, id: 'r3', type: 'VIDEO', title: 'Essay planning' }
    mockApi({
      'GET /me': me,
      'GET /subjects': subjects,
      'GET /me/bookmarks?page=1&page_size=50': () =>
        json(
          page([
            { ...NOTE, bookmarked: true },
            { ...lecture, bookmarked: true },
          ]),
        ),
    })
    const user = userEvent.setup()
    renderApp('/study/bookmarks')
    expect(await screen.findByRole('tab', { name: 'All (2)' })).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Lectures (1)' }))
    const panel = screen.getByRole('tabpanel')
    expect(within(panel).getByRole('link', { name: 'Essay planning' })).toHaveAttribute(
      'href',
      '/lectures/r3',
    )
    expect(within(panel).queryByText('Constitution notes')).not.toBeInTheDocument()
  })
})

describe('MaterialPage', () => {
  it('shows the source, a contents list and no download when not cleared', async () => {
    mockApi({ 'GET /me': me, 'GET /materials/r1': () => json({ ...DETAIL, has_file: true }) })
    renderApp('/study/materials/r1')
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Constitution notes' }),
    ).toBeVisible()
    expect(screen.getByText(/Source: CSS Compass AI team, Team notes/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Drafting' })).toHaveAttribute('href', '#drafting')
    expect(screen.getByText(/not cleared for download/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Download PDF' })).not.toBeInTheDocument()
  })

  it('offers the PDF when the source is cleared', async () => {
    mockApi({
      'GET /me': me,
      'GET /materials/r2': () =>
        json({
          ...DETAIL,
          id: 'r2',
          type: 'PAPER',
          body_markdown: null,
          has_file: true,
          downloadable: true,
        }),
    })
    renderApp('/study/materials/r2')
    expect(await screen.findByRole('link', { name: 'Download PDF' })).toHaveAttribute(
      'href',
      '/api/v1/materials/r2/file',
    )
  })

  it('records one OPENED per visit and a DOWNLOADED per click (API-41)', async () => {
    const recorded = (init: RequestInit) => {
      const body = JSON.parse(String(init.body)) as { resource_id: string; event: string }
      return json({ id: 'e1', ...body, at: '2026-12-07T00:00:00Z' }, 201)
    }
    const fetchMock = mockApi({
      'GET /me': me,
      'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
      'GET /materials/r2': () =>
        json({ ...DETAIL, id: 'r2', type: 'PAPER', has_file: true, downloadable: true }),
      'POST /me/activity': recorded,
    })
    const posted = () =>
      fetchMock.mock.calls
        .filter(([url, init]) => url === '/api/v1/me/activity' && init?.method === 'POST')
        .map(([, init]) => JSON.parse(String(init?.body)))
    renderApp('/study/materials/r2')
    const download = await screen.findByRole('link', { name: 'Download PDF' })
    await waitFor(() => expect(posted()).toEqual([{ resource_id: 'r2', event: 'OPENED' }]))
    download.addEventListener('click', (event) => event.preventDefault())
    await userEvent.click(download)
    await waitFor(() =>
      expect(posted()).toEqual([
        { resource_id: 'r2', event: 'OPENED' },
        { resource_id: 'r2', event: 'DOWNLOADED' },
      ]),
    )
  })

  it('lists lectures that share the note subject and topic (FR-075)', async () => {
    const lecture = {
      ...NOTE,
      id: 'v1',
      type: 'VIDEO' as const,
      title: 'The 1973 Constitution explained',
      youtube_video_id: 'abcdefghijk',
      channel: 'Civics channel',
      duration_seconds: 600,
    }
    mockApi({
      'GET /me': me,
      'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
      'POST /me/activity': () => json({}, 201),
      'GET /materials/r1': () => json(DETAIL),
      [`GET /lectures?subject_id=${PA}&topic_id=t1&page_size=12`]: () => json(page([lecture])),
    })
    renderApp('/study/materials/r1')
    const related = await screen.findByRole('heading', { name: 'Related lectures' })
    const card = related.parentElement!
    expect(
      await within(card).findByRole('link', { name: 'The 1973 Constitution explained' }),
    ).toHaveAttribute('href', '/lectures/v1')
    expect(within(card).getByRole('link', { name: 'Watch on YouTube' })).toHaveAttribute(
      'href',
      'https://www.youtube.com/watch?v=abcdefghijk',
    )
  })

  it('keeps the page working when recording fails', async () => {
    mockApi({
      'GET /me': me,
      'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
      [`GET /lectures?subject_id=${PA}&topic_id=t1&page_size=12`]: () => json(page([])),
      'GET /materials/r1': () => json(DETAIL),
      'POST /me/activity': () => apiError(503, 'UNAVAILABLE', 'down'),
    })
    renderApp('/study/materials/r1')
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Constitution notes' }),
    ).toBeVisible()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows a clear message for a withdrawn item', async () => {
    mockApi({ 'GET /me': me, 'GET /materials/r9': () => apiError(404, 'NOT_FOUND', 'gone') })
    renderApp('/study/materials/r9')
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(/not available/i))
  })
})

describe('Markdown', () => {
  it('renders structure but never raw HTML or script links', () => {
    const { container } = render(
      <Markdown
        source={
          '## Title\n\n- one\n- two\n\n> quoted\n\n<script>alert(1)</script> [bad](javascript:alert(1)) [ok](https://example.test)'
        }
      />,
    )
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelectorAll('li')).toHaveLength(2)
    expect(container.querySelector('blockquote')).toHaveTextContent('quoted')
    expect(container.querySelector('a[href^="javascript"]')).toBeNull()
    expect(container.querySelector('a[href="https://example.test"]')).not.toBeNull()
    expect(container).toHaveTextContent('<script>alert(1)</script>')
  })
})
