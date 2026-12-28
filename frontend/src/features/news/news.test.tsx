import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { AdminArticle, Article } from '@/api/news'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => vi.unstubAllGlobals())

const ADMIN_ME = { ...ME, role: 'ADMIN' }

const TALKS: Article = {
  id: 'n1',
  title: 'Talks resume on river data',
  text: 'Officials met to discuss how flow data is shared.',
  text_kind: 'SUMMARY',
  categories: ['PAKISTAN'],
  source_name: 'Sample outlet',
  source_url: 'https://news.example.test/talks',
  published_at: '2026-12-03T00:00:00Z',
  reviewed_at: '2026-12-04T00:00:00Z',
}
const BANK: Article = {
  ...TALKS,
  id: 'n2',
  title: 'Central bank holds the policy rate',
  text: 'The rate was unchanged.',
  text_kind: 'EXCERPT',
  categories: ['ECONOMY'],
}

const page = (items: Article[]) => ({ items, page: 1, page_size: 10, total: items.length })

describe('NewsPage', () => {
  it('lists reviewed items with source links and filters by category tab', async () => {
    mockApi({
      'GET /me': () => json(ME),
      'GET /current-affairs?page=1&page_size=10': () => json(page([TALKS, BANK])),
      'GET /current-affairs?category=ECONOMY&page=1&page_size=10': () => json(page([BANK])),
    })
    const user = userEvent.setup()
    renderApp('/current-affairs')

    expect(await screen.findByRole('heading', { name: TALKS.title })).toBeInTheDocument()
    expect(screen.getByText('Summary written by staff · Pakistan')).toBeInTheDocument()
    expect(screen.getByText('Excerpt from the source · Economy')).toBeInTheDocument()
    const link = screen.getByRole('link', { name: `Read at the source: ${TALKS.title}` })
    expect(link).toHaveAttribute('href', TALKS.source_url)
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')

    await user.click(screen.getByRole('tab', { name: 'Economy' }))
    expect(await screen.findByRole('heading', { name: BANK.title })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: TALKS.title })).not.toBeInTheDocument()
  })

  it('links an item to its related subjects', async () => {
    const withSubjects: Article = {
      ...TALKS,
      subjects: [
        { id: 's1', code: 'PA', name: 'Pakistan Affairs' },
        { id: 's2', code: 'CA', name: 'Current Affairs' },
      ],
    }
    mockApi({
      'GET /me': () => json(ME),
      'GET /current-affairs?page=1&page_size=10': () => json(page([withSubjects])),
    })
    renderApp('/current-affairs')
    const link = await screen.findByRole('link', { name: 'Pakistan Affairs' })
    expect(link).toHaveAttribute('href', '/study/subjects/s1')
    expect(screen.getByRole('link', { name: 'Current Affairs' })).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    mockApi({
      'GET /me': () => json(ME),
      'GET /current-affairs?page=1&page_size=10': () => json(page([])),
    })
    renderApp('/current-affairs')
    expect(await screen.findByText(/No reviewed news has been published yet/)).toBeInTheDocument()
  })

  it('shows an error with a retry', async () => {
    mockApi({
      'GET /me': () => json(ME),
      'GET /current-affairs?page=1&page_size=10': [
        () => apiError(503, 'DEPENDENCY_UNAVAILABLE'),
        () => json(page([TALKS])),
      ],
    })
    const user = userEvent.setup()
    renderApp('/current-affairs')
    await user.click(await screen.findByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('heading', { name: TALKS.title })).toBeInTheDocument()
  })
})

const DRAFT: AdminArticle = {
  id: 'a1',
  title: 'Floods hit the Indus basin',
  permitted_excerpt: 'Monsoon warnings.',
  summary: null,
  categories: [],
  matched_terms: ['monsoon'],
  score: 0.33,
  review_flag: 'WEAK',
  origin: 'RSS',
  source_name: 'Sample outlet',
  source_url: 'https://news.example.test/floods',
  published_at: '2026-12-03T00:00:00Z',
  status: 'DRAFT',
  revision: 1,
}
const adminPage = (items: AdminArticle[]) => ({
  items,
  page: 1,
  page_size: 10,
  total: items.length,
})
const LIST = 'GET /admin/current-affairs?page=1&page_size=10'
const NO_FEED = {
  configured: false,
  source_id: null,
  name: null,
  last_success_at: null,
  last_job_id: null,
}

describe('CurrentAffairsPage (admin)', () => {
  it('says import is off when no feed is configured and lets staff fix the category', async () => {
    const fetchMock = mockApi({
      'GET /me': () => json(ADMIN_ME),
      [LIST]: () => json(adminPage([DRAFT])),
      'GET /admin/current-affairs/source': () => json(NO_FEED),
      'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
      'PATCH /admin/current-affairs/a1': () => json({ id: 'a1', status: 'DRAFT', revision: 2 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/current-affairs')

    expect(await screen.findByText('Automatic import is turned off.')).toBeInTheDocument()
    expect(await screen.findByText(/Held: weak match/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Import from/ })).not.toBeInTheDocument()

    const row = screen.getByRole('heading', { name: DRAFT.title }).closest('section')!
    await user.selectOptions(within(row).getByLabelText('Category'), 'PAKISTAN')
    const patch = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH')!
    expect(JSON.parse(String(patch[1]?.body))).toEqual({
      expected_revision: 1,
      categories: ['PAKISTAN'],
    })
  })

  it('shows what the trained model said and why an item is held', async () => {
    const unsure: AdminArticle = {
      ...DRAFT,
      review_flag: 'LOW_CONFIDENCE',
      classifier: { version: 'news-test-1', label: 'ENVIRONMENT', confidence: 0.899 },
    }
    const sport: AdminArticle = {
      ...DRAFT,
      id: 'a2',
      title: 'Home side wins the final',
      review_flag: 'NOT_RELEVANT',
      classifier: { version: 'news-test-1', label: 'NOT_RELEVANT', confidence: 0.97 },
    }
    mockApi({
      'GET /me': () => json(ADMIN_ME),
      [LIST]: () => json(adminPage([unsure, sport])),
      'GET /admin/current-affairs/source': () => json(NO_FEED),
    })
    renderApp('/admin/current-affairs')

    const row = (await screen.findByRole('heading', { name: DRAFT.title })).closest('section')!
    expect(within(row).getByText(/best guess: Environment \(89% confident\)/)).toBeInTheDocument()
    expect(within(row).getByText(/Held: the model is not sure enough/)).toBeInTheDocument()
    const other = screen.getByRole('heading', { name: sport.title }).closest('section')!
    expect(
      within(other).getByText(/best guess: not relevant \(97% confident\)/),
    ).toBeInTheDocument()
    expect(within(other).getByText(/Reject it, or choose a category/)).toBeInTheDocument()
  })

  it('names the older item that shares a headline, and keeps the older flag text for old rows', async () => {
    const shared: AdminArticle = {
      ...DRAFT,
      id: 'a2',
      title: 'FLOODS HIT THE INDUS BASIN!',
      source_name: 'Another outlet',
      source_url: 'https://other.example.test/floods',
      review_flag: 'DUPLICATE_TITLE',
      same_title_as: {
        id: 'a1',
        title: DRAFT.title,
        source_name: 'Sample outlet',
        status: 'PUBLISHED',
      },
    }
    const legacy: AdminArticle = {
      ...DRAFT,
      id: 'a3',
      title: 'An item stored before the note existed',
      review_flag: 'DUPLICATE_TITLE',
    }
    mockApi({
      'GET /me': () => json(ADMIN_ME),
      [LIST]: () => json(adminPage([shared, legacy])),
      'GET /admin/current-affairs/source': () => json(NO_FEED),
    })
    renderApp('/admin/current-affairs')

    const row = (await screen.findByRole('heading', { name: shared.title })).closest('section')!
    expect(
      within(row).getByText(
        /Same headline as “Floods hit the Indus basin” from Sample outlet \(published\)/,
      ),
    ).toBeInTheDocument()
    expect(within(row).getByText(/Both are kept as separate items/)).toBeInTheDocument()
    expect(within(row).queryByText(/Held: the same headline/)).not.toBeInTheDocument()

    const old = screen.getByRole('heading', { name: legacy.title }).closest('section')!
    expect(within(old).getByText('Held: the same headline is already stored.')).toBeInTheDocument()
    expect(within(old).queryByText(/Same headline as/)).not.toBeInTheDocument()
  })

  it('submits a draft for review through API-32', async () => {
    const fetchMock = mockApi({
      'GET /me': () => json(ADMIN_ME),
      [LIST]: () => json(adminPage([{ ...DRAFT, categories: ['ENVIRONMENT'], review_flag: null }])),
      'GET /admin/current-affairs/source': () => json(NO_FEED),
      'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
      'POST /admin/content/article/a1/review': () =>
        json({ id: 'a1', status: 'PENDING_REVIEW', revision: 2 }),
    })
    const user = userEvent.setup()
    renderApp('/admin/current-affairs')
    await user.click(
      await screen.findByRole('button', { name: `Submit for review: ${DRAFT.title}` }),
    )
    const post = fetchMock.mock.calls.find(([url]) => String(url).includes('/review'))!
    expect(JSON.parse(String(post[1]?.body))).toEqual({ decision: 'SUBMIT', expected_revision: 1 })
  })

  it('queues an import and shows the result', async () => {
    mockApi({
      'GET /me': () => json(ADMIN_ME),
      [LIST]: () => json(adminPage([])),
      'GET /admin/current-affairs/source': () =>
        json({ ...NO_FEED, configured: true, name: 'Sample outlet' }),
      'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
      'POST /admin/current-affairs/sync': () => json({ job_id: 'j1' }, 202),
      'GET /admin/jobs/j1': () =>
        json({
          id: 'j1',
          source_id: 's',
          state: 'DONE',
          fetched: 3,
          kept: 2,
          duplicates: 1,
          rejected: 0,
          held: 1,
          last_error: null,
          updated_at: '2026-12-06T10:00:02Z',
          finished_at: '2026-12-06T10:00:02Z',
          last_success_at: '2026-12-06T10:00:02Z',
        }),
    })
    const user = userEvent.setup()
    renderApp('/admin/current-affairs')
    await user.click(await screen.findByRole('button', { name: 'Import from Sample outlet' }))
    expect(await screen.findByText(/Import finished: 2 new, 1 already stored/)).toBeInTheDocument()
  })

  it('shows a failed import without hiding the list', async () => {
    mockApi({
      'GET /me': () => json(ADMIN_ME),
      [LIST]: () => json(adminPage([DRAFT])),
      'GET /admin/current-affairs/source': () =>
        json({
          ...NO_FEED,
          configured: true,
          name: 'Sample outlet',
          last_job_id: 'j9',
          last_success_at: '2026-12-05T09:00:00Z',
        }),
      'GET /admin/jobs/j9': () =>
        json({
          id: 'j9',
          source_id: 's',
          state: 'FAILED',
          fetched: 0,
          kept: 0,
          duplicates: 0,
          rejected: 0,
          held: 0,
          last_error: 'The feed could not be reached.',
          updated_at: '2026-12-06T10:00:02Z',
          finished_at: '2026-12-06T10:00:02Z',
          last_success_at: '2026-12-05T09:00:00Z',
        }),
    })
    renderApp('/admin/current-affairs')
    expect(await screen.findByText(/The feed could not be reached/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: DRAFT.title })).toBeInTheDocument()
    expect(screen.getByText(/Last successful import:/)).toBeInTheDocument()
  })

  it('refuses students', async () => {
    mockApi({ 'GET /me': () => json(ME) })
    renderApp('/admin/current-affairs')
    expect(screen.queryByText('Current affairs')).not.toBeInTheDocument()
  })
})
