import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Lecture, LectureRelated } from '@/api/lectures'
import type { NextAction, RecommendationItem } from '@/api/recommendations'
import type { SubjectProgressRow } from '@/api/subjectProgress'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => vi.unstubAllGlobals())

const me = () => json(ME)
const PA = 'a'.repeat(24)
const ESSAY = 'b'.repeat(24)

const ANALYTICS = {
  by_method: {
    objective: { attempted: 0, correct: 0, pct: null, scale: '0-100 % of marks' },
    semantic: { evaluated: 0, mean_coverage: null, scale: '0-1 advisory coverage index' },
    reviewer: { reviewed: 0, pending: 0, mean_pct: null, scale: '0-100 % of marks' },
  },
  by_topic: [],
  by_type: [],
  over_time: [],
  empty: true,
  generated_at: '2026-12-10T00:00:00Z',
}

const ROWS: SubjectProgressRow[] = [
  {
    subject_id: PA,
    subject_name: 'Pakistan Affairs',
    questions_attempted: 4,
    questions_available: 12,
    resources_opened: 2,
    resources_available: 8,
  },
  {
    subject_id: ESSAY,
    subject_name: 'English Essay',
    questions_attempted: 0,
    questions_available: 0,
    resources_opened: 0,
    resources_available: 0,
  },
]

const ITEM: RecommendationItem = {
  topic_id: 't1',
  topic_name: 'Constitutional development',
  subject_id: PA,
  subject_name: 'Pakistan Affairs',
  reason: 'WEAK_TOPIC',
  label: 'NEEDS_PRACTICE',
  evidence_count: 4,
  method: 'OBJECTIVE',
  smoothed_score: 0.3333,
  s_rank: 0.3333,
  focus_question_type: 'MCQ',
  practice: { subject_id: PA, topic_ids: ['t1'] },
  resources: [
    {
      id: 'n1',
      type: 'NOTE',
      title: 'Constitution notes',
      subject_id: PA,
      topic_ids: ['t1'],
      year: null,
      has_file: false,
      bookmarked: false,
      rank: 0.8,
      inputs: { need: 0.6667, type_match: 1, not_opened: 1 },
    },
  ],
}

function action(overrides: Partial<NextAction>): NextAction {
  return {
    state: 'RESOURCE',
    message: 'Based on your latest marks on distinct questions.',
    rule_version: 'M04-R1',
    cold_start: false,
    item: ITEM,
    alternative: null,
    practice_questions: 6,
    ...overrides,
  }
}

function progressPage(next: NextAction | (() => Response), rows: SubjectProgressRow[] = ROWS) {
  return mockApi({
    'GET /me': me,
    'GET /me/analytics': () => json(ANALYTICS),
    'GET /me/subject-progress': () => json({ items: rows }),
    'GET /me/next-action': typeof next === 'function' ? next : () => json(next),
  })
}

describe('subject progress (FR-004)', () => {
  it('shows questions attempted and resources opened as separate counts of what is approved', async () => {
    progressPage(action({}))
    renderApp('/progress')
    expect(
      await screen.findByText('4 of 12 questions attempted', {}, { timeout: 5000 }),
    ).toBeInTheDocument()
    expect(screen.getByText('2 of 8 resources opened')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Pakistan Affairs' })).toHaveAttribute(
      'href',
      `/study/subjects/${PA}`,
    )
    expect(screen.getByText(/does not mean you have mastered it/)).toBeInTheDocument()
  })

  it('says "no approved content" for an empty subject, never 0 of 0 or a percentage', async () => {
    progressPage(action({}))
    renderApp('/progress')
    await screen.findByText('4 of 12 questions attempted', {}, { timeout: 5000 })
    const empty = screen.getByRole('link', { name: 'English Essay' }).closest('li')!
    expect(within(empty).getByText('No approved questions yet')).toBeInTheDocument()
    expect(within(empty).getByText('No approved resources yet')).toBeInTheDocument()
    expect(empty).not.toHaveTextContent(/0 of 0|%/)
  })

  it('shows an error with no figures when the counts cannot be loaded', async () => {
    mockApi({
      'GET /me': me,
      'GET /me/analytics': () => json(ANALYTICS),
      'GET /me/next-action': () => json(action({ state: 'NONE', item: null })),
      'GET /me/subject-progress': () => apiError(503, 'DEPENDENCY_UNAVAILABLE', 'down'),
    })
    renderApp('/progress')
    const alert = await screen.findByRole('alert')
    expect(alert).toBeInTheDocument()
    expect(screen.queryByText(/questions attempted|resources opened/)).not.toBeInTheDocument()
  })
})

describe('next step on the progress page (FR-070)', () => {
  it('shows the next resource, the data behind it, and links to read and practise', async () => {
    progressPage(action({}))
    renderApp('/progress')
    await screen.findByText(/worth revisiting/)
    const card = screen.getByRole('heading', { name: 'Your next step' }).closest('section')!
    expect(card).toHaveTextContent('Pakistan Affairs · Constitutional development')
    expect(card).toHaveTextContent('worth revisiting')
    expect(card).not.toHaveTextContent('rule M04-R1')
    expect(within(card).getByRole('link', { name: 'Constitution notes' })).toHaveAttribute(
      'href',
      '/study/materials/n1',
    )
    expect(
      within(card).getByRole('link', { name: /Practise this topic \(6 questions\)/ }),
    ).toHaveAttribute('href', `/practice?subject=${PA}&topic=t1`)
  })

  it('labels advice for a student with no history as a starting suggestion', async () => {
    const fresh = { ...ITEM, label: null, method: null, smoothed_score: null, evidence_count: 0 }
    progressPage(action({ cold_start: true, item: fresh }))
    renderApp('/progress')
    expect(await screen.findByText('Starting suggestion')).toBeInTheDocument()
    expect(screen.getByText(/no marked practice on it yet/)).toBeInTheDocument()
  })

  it('opens a lecture on its own screen', async () => {
    const lecture = { ...ITEM.resources[0], id: 'l1', type: 'VIDEO' as const, title: 'A lecture' }
    progressPage(action({ item: { ...ITEM, resources: [lecture] } }))
    renderApp('/progress')
    expect(await screen.findByRole('link', { name: 'A lecture' })).toHaveAttribute(
      'href',
      '/lectures/l1',
    )
  })

  it('says so plainly when the topic has no approved material, and still offers practice', async () => {
    progressPage(
      action({ state: 'NO_RESOURCE', item: { ...ITEM, resources: [] }, practice_questions: 1 }),
    )
    renderApp('/progress')
    expect(
      await screen.findByText('No approved study material for this topic yet.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Practise this topic \(1 question\)/ })).toBeVisible()
    expect(screen.queryByRole('link', { name: /Open material/ })).not.toBeInTheDocument()
  })

  it('names the weak topic that has no material and offers another topic to read meanwhile', async () => {
    const weak = { ...ITEM, resources: [] }
    const other = {
      ...ITEM,
      topic_id: 't2',
      topic_name: 'Freedom movement',
      resources: [{ ...ITEM.resources[0], id: 'n2', title: 'Timeline notes' }],
    }
    progressPage(action({ state: 'NO_RESOURCE', item: weak, alternative: other }))
    renderApp('/progress')
    expect(
      await screen.findByText('No approved study material for this topic yet.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Timeline notes' })).toHaveAttribute(
      'href',
      '/study/materials/n2',
    )
    expect(screen.getByText(/Meanwhile, you could read/)).toBeInTheDocument()
  })

  it('says when there is nothing to practise either, and shows no dead link', async () => {
    progressPage(
      action({ state: 'NO_RESOURCE', item: { ...ITEM, resources: [] }, practice_questions: 0 }),
    )
    renderApp('/progress')
    expect(
      await screen.findByText('There are no approved practice questions for this topic yet.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Practise this topic/ })).not.toBeInTheDocument()
  })

  it('shows the server message when there is nothing to suggest', async () => {
    progressPage(
      action({ state: 'NONE', item: null, message: 'You are strong on every topic here.' }),
    )
    renderApp('/progress')
    expect(await screen.findByText('You are strong on every topic here.')).toBeInTheDocument()
  })

  it('shows an error rather than a made-up suggestion when it cannot be loaded', async () => {
    progressPage(() => apiError(503, 'DEPENDENCY_UNAVAILABLE', 'down'))
    renderApp('/progress')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByText(/Practise this topic/)).not.toBeInTheDocument()
  })
})

const LECTURE: Lecture = {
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
  topic_names: ['Constitutional development'],
}

function lecturePage(items: Lecture[], total = items.length) {
  return { items, page: 1, page_size: 12, total }
}

describe('lectures on topic pages (FR-074)', () => {
  const topics = {
    items: [
      {
        id: 't1',
        subject_id: PA,
        parent_id: null,
        code: 'T1',
        name: 'Constitutional development',
        available_content_count: 1,
      },
    ],
  }
  const base = {
    'GET /me': me,
    'GET /subjects': () => json({ items: [] }),
    [`GET /topics?subject_id=${PA}`]: () => json(topics),
    [`GET /materials?subject_id=${PA}&topic_id=t1&page=1&page_size=20`]: () =>
      json({ items: [], page: 1, page_size: 20, total: 0 }),
  }

  it('lists the topic’s published lectures, each with the original YouTube link', async () => {
    mockApi({
      ...base,
      'GET /lectures?topic_id=t1&page_size=12': () => json(lecturePage([LECTURE])),
    })
    renderApp(`/study/search?subject=${PA}&topic=t1`)
    await screen.findByRole('link', { name: 'Federalism and resources' })
    const section = screen
      .getByRole('heading', { name: 'Lectures for this topic' })
      .closest('section')!
    expect(within(section).getByRole('link', { name: 'Federalism and resources' })).toHaveAttribute(
      'href',
      '/lectures/l1',
    )
    const original = within(section).getByRole('link', { name: 'Watch on YouTube' })
    expect(original).toHaveAttribute('href', 'https://www.youtube.com/watch?v=dQw4w9WgXcQ')
    expect(original).toHaveAttribute('rel', expect.stringContaining('noopener'))
  })

  it('has an honest empty state for a topic with no lectures', async () => {
    mockApi({
      ...base,
      'GET /lectures?topic_id=t1&page_size=12': () => json(lecturePage([])),
    })
    renderApp(`/study/search?subject=${PA}&topic=t1`)
    expect(await screen.findByText('No approved lectures here yet.')).toBeInTheDocument()
  })

  it('does not offer a YouTube link for a stored link that is not a YouTube video', async () => {
    const odd = { ...LECTURE, youtube_video_id: null, video_url: 'https://evil.test/x' }
    mockApi({
      ...base,
      'GET /lectures?topic_id=t1&page_size=12': () => json(lecturePage([odd])),
    })
    renderApp(`/study/search?subject=${PA}&topic=t1`)
    expect(await screen.findByText('The link cannot be played')).toBeInTheDocument()
    expect(document.body.innerHTML).not.toContain('evil.test')
  })

  it('shows the subject’s lectures on the subject page', async () => {
    mockApi({
      'GET /me': me,
      'GET /subjects': () =>
        json({
          items: [
            {
              id: PA,
              code: 'PA',
              name: 'Pakistan Affairs',
              group: 'COMPULSORY',
              syllabus_version: '2026',
              available_content_count: 4,
              display_order: 1,
            },
          ],
        }),
      [`GET /topics?subject_id=${PA}`]: () => json(topics),
      [`GET /lectures?subject_id=${PA}&page_size=12`]: () => json(lecturePage([LECTURE], 20)),
    })
    renderApp(`/study/subjects/${PA}?tab=lectures`)
    expect(await screen.findByRole('link', { name: 'Federalism and resources' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'See all 20 lectures' })).toHaveAttribute(
      'href',
      `/lectures?subject=${PA}`,
    )
  })
})

describe('related notes and practice on the lecture page (FR-075)', () => {
  const NOTE = {
    id: 'n1',
    type: 'NOTE' as const,
    title: 'Federalism notes',
    subject_id: PA,
    topic_ids: ['t1'],
    year: null,
    source: null,
    has_file: false,
    bookmarked: false,
  }

  function lecturePageMocks(related: LectureRelated | (() => Response)) {
    return mockApi({
      'GET /me': me,
      'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
      'GET /lectures/l1': () => json(LECTURE),
      'GET /lectures/l1/related': typeof related === 'function' ? related : () => json(related),
      'POST /me/activity': (init) =>
        json({ id: 'e1', ...JSON.parse(String(init.body)), at: '2026-12-26T00:00:00Z' }, 201),
    })
  }

  it('lists related approved notes and a practice link', async () => {
    lecturePageMocks({
      notes: [NOTE],
      practice: { subject_id: PA, topic_ids: ['t1'] },
      practice_questions: 3,
    })
    renderApp('/lectures/l1')
    expect(await screen.findByRole('link', { name: 'Federalism notes' })).toHaveAttribute(
      'href',
      '/study/materials/n1',
    )
    expect(
      screen.getByRole('link', { name: /Practise these topics \(3 questions\)/ }),
    ).toHaveAttribute('href', `/practice?subject=${PA}&topic=t1`)
  })

  it('opens practice with every topic of the lecture selected', async () => {
    lecturePageMocks({
      notes: [],
      practice: { subject_id: PA, topic_ids: ['t1', 't2'] },
      practice_questions: 5,
    })
    renderApp('/lectures/l1')
    expect(await screen.findByRole('link', { name: /Practise these topics/ })).toHaveAttribute(
      'href',
      `/practice?subject=${PA}&topic=t1&topic=t2`,
    )
  })

  it('says so when no notes or practice questions share the topics', async () => {
    lecturePageMocks({
      notes: [],
      practice: { subject_id: PA, topic_ids: ['t1'] },
      practice_questions: 0,
    })
    renderApp('/lectures/l1')
    expect(
      await screen.findByText(/No approved notes share this lecture's topics yet/),
    ).toBeInTheDocument()
    expect(
      screen.getByText('There are no approved practice questions for these topics yet.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Practise these topics/ })).not.toBeInTheDocument()
  })

  it('still plays the lecture when the related panel fails', async () => {
    lecturePageMocks(() => apiError(503, 'DEPENDENCY_UNAVAILABLE', 'down'))
    renderApp('/lectures/l1')
    expect(await screen.findByTitle('Lecture video: Federalism and resources')).toBeVisible()
    expect(await screen.findByText(/could not be loaded just now/)).toBeInTheDocument()
  })

  it('records one OPENED, not two, when a material link redirects to the lecture', async () => {
    const fetchMock = mockApi({
      'GET /me': me,
      'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
      'GET /materials/l1': () =>
        json({
          ...LECTURE,
          source: null,
          body_markdown: null,
          canonical_url: null,
          downloadable: false,
          revision: 1,
          published_at: null,
        }),
      'GET /lectures/l1': () => json(LECTURE),
      'GET /lectures/l1/related': () => json({ notes: [], practice: null, practice_questions: 0 }),
      'POST /me/activity': (init) =>
        json({ id: 'e1', ...JSON.parse(String(init.body)), at: '2026-12-26T00:00:00Z' }, 201),
    })
    renderApp('/study/materials/l1')
    await screen.findByTitle('Lecture video: Federalism and resources')
    await new Promise((resolve) => setTimeout(resolve, 100))
    const posted = fetchMock.mock.calls.filter(
      ([url, init]) => url === '/api/v1/me/activity' && init?.method === 'POST',
    )
    expect(posted).toHaveLength(1)
  })

  it('records one OPENED for the visit (FR-004)', async () => {
    const fetchMock = lecturePageMocks({ notes: [], practice: null, practice_questions: 0 })
    renderApp('/lectures/l1')
    await screen.findByTitle('Lecture video: Federalism and resources')
    const posted = () =>
      fetchMock.mock.calls
        .filter(([url, init]) => url === '/api/v1/me/activity' && init?.method === 'POST')
        .map(([, init]) => JSON.parse(String(init?.body)))
    await waitFor(() => expect(posted()).toEqual([{ resource_id: 'l1', event: 'OPENED' }]))
  })
})

describe('recommendation cards link to material and practice (FR-022)', () => {
  it('links the note, the lead button and the practice button', async () => {
    mockApi({
      'GET /me': me,
      'GET /me/recommendations': () =>
        json({
          rule_version: 'M04-R1',
          cold_start: false,
          message: 'Based on your latest marks on distinct questions.',
          items: [ITEM],
        }),
    })
    renderApp('/recommendations')
    const card = (await screen.findByText('Weak area')).closest('section')!
    expect(card).toHaveTextContent('Pakistan Affairs · Constitutional development')
    expect(within(card).getByRole('link', { name: 'Constitution notes' })).toHaveAttribute(
      'href',
      '/study/materials/n1',
    )
    expect(within(card).getByRole('link', { name: 'Open material' })).toHaveAttribute(
      'href',
      '/study/materials/n1',
    )
    const practise = within(card).getByRole('link', { name: 'Practise this topic' })
    expect(practise).toHaveAttribute('href', `/practice?subject=${PA}&topic=t1`)
    await userEvent.setup().click(within(card).getByRole('button', { name: 'Not now' }))
  })
})
