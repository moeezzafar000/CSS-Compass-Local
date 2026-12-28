import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { cloneElement, type ReactElement } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { AdminAnalytics, MyAnalytics, TrendPoint } from '@/api/analytics'
import { ADMIN } from '@/test/adminData'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

import { MethodCards } from './MethodCards'
import { TopicBars } from './TopicBars'
import { LABEL_FILLS } from './topicBarData'
import { TrendLine } from './TrendLine'
import { trendRows } from './trendData'
import { TypeBreakdown } from './TypeBreakdown'

// jsdom has no layout, so give every chart a fixed size.
vi.mock('recharts', async (original) => ({
  ...(await original<typeof import('recharts')>()),
  ResponsiveContainer: ({
    children,
  }: {
    children: ReactElement<{ width: number; height: number }>
  }) => cloneElement(children, { width: 600, height: 300 }),
}))

afterEach(() => vi.unstubAllGlobals())

const EMPTY_METHODS: MyAnalytics['by_method'] = {
  objective: { attempted: 0, correct: 0, pct: null, scale: '0-100 % of marks' },
  semantic: { evaluated: 0, mean_coverage: null, scale: '0-1 advisory coverage index' },
  reviewer: { reviewed: 0, pending: 0, mean_pct: null, scale: '0-100 % of marks' },
}

const POINTS: TrendPoint[] = [
  { week: '2026-12-07', method_family: 'OBJECTIVE', n: 2, pct: 50, config_note: null },
  { week: '2026-12-07', method_family: 'REVIEWER', n: 1, pct: 60, config_note: null },
  { week: '2026-12-21', method_family: 'OBJECTIVE', n: 1, pct: 100, config_note: 'RUBRIC_CHANGED' },
]

const MINE: MyAnalytics = {
  by_method: {
    ...EMPTY_METHODS,
    objective: { attempted: 3, correct: 2, pct: 66.67, scale: '0-100 % of marks' },
  },
  by_topic: [],
  by_type: [],
  over_time: [],
  empty: false,
  generated_at: '2026-12-10T00:00:00Z',
}

const PLATFORM: AdminAnalytics = {
  active_users: 7,
  attempts_started: 12,
  attempts_submitted: 9,
  evaluations_failed: 1,
  content_by_status: { DRAFT: 1, PENDING_REVIEW: 0, PUBLISHED: 4, REJECTED: 0, WITHDRAWN: 0 },
  resource_opens: { OPENED: 20, DOWNLOADED: 5 },
  top_resources: [{ resource_id: 'r1', title: 'Indus Waters notes', opens: 11 }],
  range: { from: null, to: null },
  generated_at: '2026-12-10T00:00:00Z',
}

describe('progress components', () => {
  it('shows two scoring cards and "No data yet" rather than 0%', () => {
    render(<MethodCards data={EMPTY_METHODS} />)

    expect(screen.getAllByRole('heading')).toHaveLength(2)
    expect(screen.getAllByText('No data yet')).toHaveLength(2)
    expect(screen.queryByText('0%')).not.toBeInTheDocument()
  })

  it('draws a topic without enough evidence as grey, with no weak or strong label', () => {
    const { container } = render(
      <TopicBars
        rows={[
          {
            topic_id: 't1',
            name: 'Economy',
            attempts: 4,
            distinct_questions: 2,
            pct: 37,
            label: 'INSUFFICIENT_EVIDENCE',
            method: 'OBJECTIVE',
          },
        ]}
      />,
    )

    expect(screen.getByRole('listitem')).toHaveTextContent(
      'Economy (Objective): 2 of 3 questions needed',
    )
    expect(screen.queryByText(/Needs practice|37%/)).not.toBeInTheDocument()
    expect(container.querySelector(`[fill="${LABEL_FILLS.NEEDS_PRACTICE}"]`)).toBeNull()
    expect(container.querySelector(`[fill="${LABEL_FILLS.INSUFFICIENT_EVIDENCE}"]`)).not.toBeNull()
  })

  it('shows awaiting review as its own series, not as a score', () => {
    render(
      <TypeBreakdown
        rows={[
          {
            question_type: 'ESSAY',
            method_family: 'REVIEWER',
            attempts: 2,
            scored: 0,
            awaiting_review: 2,
            pct: null,
          },
        ]}
      />,
    )

    // The legend entry for its own series, and the sentence under the chart.
    expect(screen.getByText('Awaiting review')).toBeInTheDocument()
    const line = screen.getByText('Essay (Reviewer)', { selector: 'span' }).closest('li')
    expect(line).toHaveTextContent('0 scored, 2 awaiting review')
    expect(line).not.toHaveTextContent('%')
  })

  it('draws one line per method and leaves missing weeks empty', () => {
    expect(trendRows(POINTS)).toEqual([
      { week: '2026-12-07', OBJECTIVE: 50, REVIEWER: 60 },
      { week: '2026-12-14' },
      { week: '2026-12-21', OBJECTIVE: 100 },
    ])
    const { container } = render(<TrendLine points={POINTS} />)

    expect(container.querySelectorAll('.recharts-line')).toHaveLength(2)
    expect(screen.getByText(/the marking rubric changed/)).toHaveTextContent('2026-12-21')
  })
})

const LEARNING = {
  'GET /me/subject-progress': () => json({ items: [] }),
  'GET /me/next-action': () =>
    json({
      state: 'NONE',
      message: 'No study material is published for these topics yet.',
      rule_version: 'M04-R1',
      cold_start: true,
      item: null,
      alternative: null,
      practice_questions: 0,
    }),
}

describe('ProgressPage', () => {
  const me = () => json(ME)

  it('shows loading, then an error with no figures, and retries', async () => {
    mockApi({
      'GET /me': me,
      ...LEARNING,
      'GET /me/analytics': [
        () => apiError(503, 'DEPENDENCY_UNAVAILABLE', 'The database is unavailable.'),
        () => json(MINE),
      ],
    })
    renderApp('/progress')

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByText(/%|No data yet/)).not.toBeInTheDocument()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('66.67%')).toBeInTheDocument()
    expect(screen.queryByText(/readiness/i)).not.toBeInTheDocument()
  })

  it('shows the empty message to a new student', async () => {
    mockApi({
      'GET /me': me,
      ...LEARNING,
      'GET /me/analytics': () => json({ ...MINE, empty: true }),
    })
    renderApp('/progress')

    expect(
      await screen.findByText('Complete a practice set to see your progress.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Objective marks')).not.toBeInTheDocument()
  })

  it('sends the filters as a query string', async () => {
    const subject = 'a'.repeat(24)
    const url = `/me/analytics?question_type=MCQ&subject_id=${subject}`
    const fetchMock = mockApi({
      'GET /me': me,
      ...LEARNING,
      'GET /me/analytics': () => json(MINE),
      [`GET ${url}`]: () => json(MINE),
      'GET /subjects': () => json({ items: [{ id: subject, name: 'Pakistan Affairs' }] }),
    })
    const user = userEvent.setup()
    renderApp('/progress')
    await screen.findByText('66.67%')

    await user.selectOptions(screen.getByLabelText('Question type'), 'MCQ')
    await screen.findByRole('option', { name: 'Pakistan Affairs' })
    await user.selectOptions(screen.getByLabelText('Subject'), subject)

    await waitFor(() => expect(fetchMock.mock.calls.map(([u]) => u)).toContain(`/api/v1${url}`))
  })

  it('sends an administrator home', async () => {
    mockApi({ 'GET /me': () => json(ADMIN) })
    renderApp('/progress')

    expect(await screen.findByRole('heading', { name: /Welcome/ })).toBeInTheDocument()
  })
})

describe('AnalyticsPage', () => {
  it('shows counts and resources, nothing about any user', async () => {
    mockApi({ 'GET /me': () => json(ADMIN), 'GET /admin/analytics': () => json(PLATFORM) })
    renderApp('/admin/analytics')

    expect(await screen.findByText('Active users')).toBeInTheDocument()
    expect(screen.getByText('Active users').parentElement).toHaveTextContent('7')
    expect(within(screen.getByRole('table')).getByText('Indus Waters notes')).toBeInTheDocument()
    expect(screen.queryByText(/@|readiness/i)).not.toBeInTheDocument()
  })

  it('does not let a student in', async () => {
    const fetchMock = mockApi({ 'GET /me': () => json(ME) })
    renderApp('/admin/analytics')

    expect(await screen.findByRole('heading', { name: 'Administrators only' })).toBeInTheDocument()
    expect(fetchMock.mock.calls.every(([u]) => !u.includes('analytics'))).toBe(true)
  })
})

it('keeps guided writing, prompt estimates and objective marks separate even at zero', () => {
  const point = POINTS[0]
  const marks: TrendPoint[] = [
    { ...point, method_family: 'SEMANTIC', pct: 75 },
    { ...point, method_family: 'PROMPT', pct: 80 },
    { ...point, method_family: 'OBJECTIVE', pct: 0 },
  ]
  expect(trendRows(marks)).toEqual([{ week: point.week, SEMANTIC: 75, PROMPT: 80, OBJECTIVE: 0 }])
})

it('shows only observed writing and does not label a zero as missing', () => {
  render(
    <MethodCards
      data={{ ...EMPTY_METHODS, guided: { earned: 0, possible: 20, count: 1, pct: 0 } }}
    />,
  )
  expect(screen.getByText('0%')).toBeInTheDocument()
  expect(screen.queryByText('Objective marks')).not.toBeInTheDocument()
})

it('shows a single week as a value, then compares like methods across different recorded weeks', () => {
  const { container, rerender } = render(<TrendLine points={[POINTS[0]]} />)
  expect(container.querySelector('.recharts-line')).toBeNull()
  expect(screen.getByText('50%')).toBeInTheDocument()
  rerender(<TrendLine points={[POINTS[0], POINTS[1], { ...POINTS[2], config_note: null }]} />)
  expect(screen.getByText(/\+50 percentage points since/)).toBeInTheDocument()
  rerender(<TrendLine points={POINTS} />)
  expect(screen.queryByText(/percentage points since/)).not.toBeInTheDocument()
})
