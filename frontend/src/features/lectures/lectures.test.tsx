import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Lecture } from '@/api/lectures'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

import { embedUrl, watchUrl } from './format'

afterEach(() => vi.unstubAllGlobals())

const PA = 'a'.repeat(24)
const ESSAY = 'b'.repeat(24)

const FEDERALISM: Lecture = {
  id: 'l1',
  type: 'VIDEO',
  title: 'Federalism and resources',
  subject_id: PA,
  topic_ids: ['t1'],
  year: null,
  has_file: false,
  bookmarked: false,
  video_url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
  youtube_video_id: 'dQw4w9WgXcQ',
  channel: 'Sample Channel',
  duration_min: 31,
  subject_name: 'Pakistan Affairs',
  topic_names: ['Federalism and the 18th Amendment'],
}
const PLANNING: Lecture = {
  ...FEDERALISM,
  id: 'l2',
  title: 'Essay planning',
  subject_id: ESSAY,
  subject_name: 'English Essay',
  topic_names: [],
  duration_min: null,
  channel: null,
}

function page(items: Lecture[], total = items.length, number = 1) {
  return { items, page: number, page_size: 12, total }
}

const me = () => json(ME)
const ALL = 'GET /lectures?page_size=50'

describe('LecturesPage', () => {
  it('lists published lectures with subject tabs and filters by subject', async () => {
    mockApi({
      'GET /me': me,
      [ALL]: () => json(page([FEDERALISM, PLANNING])),
      'GET /lectures?page=1&page_size=12': () => json(page([FEDERALISM, PLANNING])),
      [`GET /lectures?subject_id=${ESSAY}&page=1&page_size=12`]: () => json(page([PLANNING])),
    })
    const user = userEvent.setup()
    renderApp('/lectures')

    expect(
      await screen.findByRole('heading', { name: 'Federalism and resources' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Pakistan Affairs · 31 min')).toBeInTheDocument()
    const tabs = within(screen.getByRole('tablist', { name: 'Subjects' })).getAllByRole('tab')
    expect(tabs.map((tab) => tab.textContent)).toEqual(['All', 'English Essay', 'Pakistan Affairs'])
    expect(tabs[0]).toHaveAttribute('aria-selected', 'true')

    await user.click(screen.getByRole('tab', { name: 'English Essay' }))
    expect(await screen.findByRole('heading', { name: 'Essay planning' })).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'Federalism and resources' }),
    ).not.toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'English Essay' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    expect(screen.getByText('English Essay', { selector: 'li' })).toBeInTheDocument()
  })

  it('moves between tabs with the arrow keys', async () => {
    mockApi({
      'GET /me': me,
      [ALL]: () => json(page([FEDERALISM, PLANNING])),
      'GET /lectures?page=1&page_size=12': () => json(page([FEDERALISM, PLANNING])),
      [`GET /lectures?subject_id=${ESSAY}&page=1&page_size=12`]: () => json(page([PLANNING])),
    })
    const user = userEvent.setup()
    renderApp('/lectures')

    const all = await screen.findByRole('tab', { name: 'All' })
    all.focus()
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'English Essay' })).toHaveFocus()
    expect(await screen.findByRole('heading', { name: 'Essay planning' })).toBeInTheDocument()
  })

  it('says so when nothing is published, and shows no tabs', async () => {
    mockApi({
      'GET /me': me,
      [ALL]: () => json(page([])),
      'GET /lectures?page=1&page_size=12': () => json(page([])),
    })
    renderApp('/lectures')

    expect(await screen.findByText('No lectures have been published yet.')).toBeInTheDocument()
    expect(screen.queryByRole('tablist')).not.toBeInTheDocument()
  })

  it('pages through more than one page of lectures', async () => {
    mockApi({
      'GET /me': me,
      [ALL]: () => json(page([FEDERALISM])),
      'GET /lectures?page=1&page_size=12': () => json(page([FEDERALISM], 13)),
      'GET /lectures?page=2&page_size=12': () => json(page([PLANNING], 13, 2)),
    })
    const user = userEvent.setup()
    renderApp('/lectures')

    expect(await screen.findByText('Page 1 of 2 (13 total)')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByRole('heading', { name: 'Essay planning' })).toBeInTheDocument()
  })

  it('shows an error with Retry instead of an empty list', async () => {
    mockApi({
      'GET /me': me,
      [ALL]: () => apiError(503, 'DEPENDENCY_UNAVAILABLE'),
      'GET /lectures?page=1&page_size=12': [
        () => apiError(503, 'DEPENDENCY_UNAVAILABLE'),
        () => json(page([FEDERALISM])),
      ],
    })
    const user = userEvent.setup()
    renderApp('/lectures')

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByText('No lectures have been published yet.')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(
      await screen.findByRole('heading', { name: 'Federalism and resources' }),
    ).toBeInTheDocument()
  })

  it('opens a lecture from its card', async () => {
    mockApi({
      'GET /me': me,
      [ALL]: () => json(page([FEDERALISM])),
      'GET /lectures?page=1&page_size=12': () => json(page([FEDERALISM])),
      'GET /lectures/l1': () => json(FEDERALISM),
    })
    const user = userEvent.setup()
    renderApp('/lectures')

    await user.click(await screen.findByRole('link', { name: /Federalism and resources/ }))
    expect(await screen.findByTitle('Lecture video: Federalism and resources')).toBeInTheDocument()
  })

  it('sends signed-out visitors to log in', async () => {
    mockApi({ 'GET /me': () => apiError(401, 'UNAUTHENTICATED') })
    renderApp('/lectures')
    expect(await screen.findByRole('button', { name: /log in|sign in/i })).toBeInTheDocument()
  })
})

describe('LecturePlayerPage', () => {
  it('plays the YouTube video in an embedded player and describes the lecture', async () => {
    mockApi({ 'GET /me': me, 'GET /lectures/l1': () => json(FEDERALISM) })
    renderApp('/lectures/l1')

    const frame = await screen.findByTitle('Lecture video: Federalism and resources')
    expect(frame).toHaveAttribute('src', embedUrl('dQw4w9WgXcQ'))
    expect(frame.getAttribute('src')).toMatch(/^https:\/\/www\.youtube-nocookie\.com\/embed\//)
    expect(screen.getByRole('heading', { name: 'Federalism and resources' })).toBeInTheDocument()
    expect(screen.getByText('Sample Channel', { selector: 'dd' })).toBeInTheDocument()
    expect(screen.getByText('31 min', { selector: 'dd' })).toBeInTheDocument()
    const link = screen.getByRole('link', { name: 'Watch on YouTube' })
    expect(link).toHaveAttribute('href', watchUrl('dQw4w9WgXcQ'))
    expect(link).toHaveAttribute('rel', expect.stringContaining('noopener'))
    const crumbs = within(screen.getByRole('navigation', { name: 'Breadcrumb' }))
    expect(crumbs.getByRole('link', { name: 'Lectures' })).toHaveAttribute('href', '/lectures')
  })

  it('leaves out details the lecture does not have', async () => {
    mockApi({ 'GET /me': me, 'GET /lectures/l2': () => json(PLANNING) })
    renderApp('/lectures/l2')

    await screen.findByRole('heading', { name: 'Essay planning' })
    expect(screen.queryByText('Channel', { selector: 'dt' })).not.toBeInTheDocument()
    expect(screen.queryByText('Length', { selector: 'dt' })).not.toBeInTheDocument()
    expect(screen.queryByText('Topics', { selector: 'dt' })).not.toBeInTheDocument()
  })

  it('never loads a link that is not a YouTube video', async () => {
    const odd = { ...FEDERALISM, youtube_video_id: null, video_url: 'https://evil.test/x' }
    mockApi({ 'GET /me': me, 'GET /lectures/l1': () => json(odd) })
    const { container } = renderApp('/lectures/l1')

    expect(await screen.findByText(/not a YouTube video/)).toBeInTheDocument()
    expect(container.querySelector('iframe')).toBeNull()
    expect(screen.queryByRole('link', { name: 'Watch on YouTube' })).not.toBeInTheDocument()
    expect(document.body.innerHTML).not.toContain('evil.test')
  })

  it('shows a clear message for a lecture that is not available', async () => {
    mockApi({ 'GET /me': me, 'GET /lectures/gone': () => apiError(404, 'NOT_FOUND') })
    renderApp('/lectures/gone')

    expect(await screen.findByText(/not available/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to lectures' })).toHaveAttribute(
      'href',
      '/lectures',
    )
  })
})
