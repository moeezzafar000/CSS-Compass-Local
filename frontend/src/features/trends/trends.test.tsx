import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Trends } from '@/api/trends'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => vi.unstubAllGlobals())

const subject = (id: string, name: string, order: number) => ({
  id,
  code: name.slice(0, 2),
  name,
  group: 'COMPULSORY',
  syllabus_version: '2026',
  available_content_count: 0,
  display_order: order,
})
const SUBJECTS = {
  items: [subject('s1', 'Pakistan Affairs', 1), subject('s2', 'Islamic Studies', 2)],
}

const ENOUGH: Trends = {
  rule_version: 'M06-R2',
  papers_counted: 5,
  questions_counted: 12,
  paper_years: [2021, 2022, 2023, 2024, 2025],
  min_papers: 5,
  enough_data: true,
  message: 'History only.',
  papers: [2021, 2022, 2023, 2024, 2025].map((year) => ({
    year,
    questions: 2,
    weight: 1,
    expected_questions: null,
  })),
  missing_years: [],
  unavailable: [],
  multi_topic_questions: 0,
  limitations: ['Counts cover only the questions that were transcribed.'],
  items: [
    {
      topic_id: 't1',
      name: 'Kashmir',
      count: 4,
      years: [2021, 2023, 2024, 2025],
      last_year: 2025,
      frequency: 0.8,
      recency: 0.9,
      rank: 1,
      score: 0.83,
      questions: [
        { year: 2021, question_no: 2, topic_count: 1 },
        { year: 2023, question_no: 5, topic_count: 1 },
        { year: 2024, question_no: 1, topic_count: 1 },
        { year: 2025, question_no: 7, topic_count: 1 },
      ],
    },
    {
      topic_id: 't2',
      name: 'Water',
      count: 1,
      years: [2022],
      last_year: 2022,
      frequency: 0.2,
      recency: 0.1,
      rank: 2,
      score: 0.17,
      questions: [{ year: 2022, question_no: null, topic_count: 1 }],
    },
  ],
}
const THIN: Trends = {
  ...ENOUGH,
  papers_counted: 3,
  paper_years: [2021, 2022, 2023],
  enough_data: false,
  message:
    'Small inventory: only 3 papers are recorded (fewer than 5). The ranking below is shown.',
  papers: [
    { year: 2021, questions: 3, weight: 0.3333, expected_questions: 8 },
    { year: 2023, questions: 1, weight: 1, expected_questions: null },
  ],
  missing_years: [2022],
  unavailable: [{ year: 2020, reason: 'Paper not published.' }],
  multi_topic_questions: 1,
  limitations: [
    'Counts cover only the questions that were transcribed.',
    'Fewer than 5 papers are recorded (3), so this ranking rests on little data.',
  ],
  items: [
    {
      topic_id: 't1',
      name: 'Kashmir',
      count: 2,
      years: [2021, 2023],
      last_year: 2023,
      frequency: 0.6667,
      recency: 0.7273,
      rank: 1,
      score: 0.6848,
      questions: [
        { year: 2021, question_no: 2, topic_count: 1 },
        { year: 2023, question_no: 5, topic_count: 2 },
      ],
    },
  ],
}

const base = { 'GET /me': () => json(ME), 'GET /subjects': () => json(SUBJECTS) }

describe('TrendsPage', () => {
  it('shows bars, the last-five grid and the not-a-forecast warning', async () => {
    mockApi({ ...base, 'GET /topics/trends?subject_id=s1': () => json(ENOUGH) })
    renderApp('/trends')
    expect(await screen.findByText('4 of 5')).toBeInTheDocument()
    expect(screen.getByText(/^80% of papers/)).toBeInTheDocument()
    expect(screen.getByText('History, not a forecast')).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: '2025' })).toBeInTheDocument()
    expect(screen.queryByText('Coverage warning')).not.toBeInTheDocument()
  })

  it('shows the rank and the numbers behind each score', async () => {
    mockApi({ ...base, 'GET /topics/trends?subject_id=s1': () => json(ENOUGH) })
    renderApp('/trends')
    expect(await screen.findByText('1. Kashmir')).toBeVisible()
    expect(screen.getByText('2. Water')).toBeVisible()
    expect(
      screen.getByText(
        /Score 0\.8300 = 0\.7 × frequency 0\.8000 \+ 0\.3 × recency 0\.9000 · last seen 2025/,
      ),
    ).toBeVisible()
  })

  it('ranks a small inventory and warns that it is small', async () => {
    mockApi({ ...base, 'GET /topics/trends?subject_id=s1': () => json(THIN) })
    renderApp('/trends')
    expect(await screen.findByText('Coverage warning')).toBeInTheDocument()
    expect(screen.getByText(/only 3 papers are recorded/)).toBeInTheDocument()
    expect(screen.getByText('Papers in which each topic appeared')).toBeInTheDocument()
    expect(screen.getByText('1. Kashmir')).toBeVisible()
    expect(screen.getByText(/Score 0\.6848/)).toBeVisible()
    expect(screen.getByRole('progressbar')).toBeInTheDocument()
  })

  it('lists the papers counted, the gap and the limits, and names each question', async () => {
    mockApi({ ...base, 'GET /topics/trends?subject_id=s1': () => json(THIN) })
    renderApp('/trends')
    const inventory = await screen.findByRole('region', { name: 'Paper inventory' })
    expect(inventory).toHaveTextContent('Incomplete inventory')
    expect(inventory).toHaveTextContent('No paper is recorded for 2022.')
    expect(inventory).toHaveTextContent('Fewer than 5 papers are recorded (3)')
    expect(screen.getByRole('rowheader', { name: '2021' })).toBeInTheDocument()
    expect(screen.getByText(/67% of papers · 2021 Q2, 2023 Q5\*/)).toBeInTheDocument()
  })

  it('shows the real paper size, papers not available and multi-topic questions (D53)', async () => {
    mockApi({ ...base, 'GET /topics/trends?subject_id=s1': () => json(THIN) })
    renderApp('/trends')
    const inventory = await screen.findByRole('region', { name: 'Paper inventory' })
    expect(screen.getByRole('columnheader', { name: 'In the paper' })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: /2021 3 8/ })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: /2023 1 Not recorded/ })).toBeInTheDocument()
    expect(inventory).toHaveTextContent('Papers not available')
    expect(inventory).toHaveTextContent('2020: Paper not published.')
    expect(screen.getByText(/Tagged with more than one topic/)).toHaveTextContent('1 question')
  })

  it('shows source questions on the ranked view and no gap notice for a full run', async () => {
    mockApi({ ...base, 'GET /topics/trends?subject_id=s1': () => json(ENOUGH) })
    renderApp('/trends')
    expect(
      await screen.findByText(/80% of papers · 2021 Q2, 2023 Q5, 2024 Q1, 2025 Q7/),
    ).toBeVisible()
    expect(screen.getByText(/20% of papers · 2022$/)).toBeVisible()
    expect(screen.queryByText('Incomplete inventory')).not.toBeInTheDocument()
    expect(screen.getByText(/Counts cover only the questions that were transcribed/)).toBeVisible()
  })

  it('still explains the limits when no paper is recorded', async () => {
    mockApi({
      ...base,
      'GET /topics/trends?subject_id=s1': () =>
        json({
          ...ENOUGH,
          papers_counted: 0,
          questions_counted: 0,
          paper_years: [],
          enough_data: false,
          message: 'No past-paper questions are tagged for this subject yet.',
          papers: [],
          items: [],
        }),
    })
    renderApp('/trends')
    expect(await screen.findByText(/No past-paper questions are tagged/)).toBeVisible()
    expect(screen.getByText(/Counts cover only the questions that were transcribed/)).toBeVisible()
  })

  it('switches subject with the tabs', async () => {
    mockApi({
      ...base,
      'GET /topics/trends?subject_id=s1': () => json(ENOUGH),
      'GET /topics/trends?subject_id=s2': () =>
        json({
          ...THIN,
          paper_years: [],
          papers_counted: 0,
          message: 'No past-paper questions are tagged for this subject yet.',
          items: [],
        }),
    })
    renderApp('/trends')
    await screen.findByText('4 of 5')
    await userEvent.click(screen.getByRole('tab', { name: 'Islamic Studies' }))
    expect(await screen.findByText(/No past-paper questions are tagged/)).toBeInTheDocument()
  })

  it('shows an error and no figures when the server is unavailable', async () => {
    mockApi({
      ...base,
      'GET /topics/trends?subject_id=s1': () => apiError(503, 'DEPENDENCY_UNAVAILABLE', 'down'),
    })
    renderApp('/trends')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByText('Kashmir')).not.toBeInTheDocument()
  })

  it('keeps admins out', async () => {
    mockApi({ 'GET /me': () => json({ ...ME, role: 'ADMIN' }) })
    renderApp('/trends')
    await waitFor(() => expect(screen.queryByText('Past-paper trends')).not.toBeInTheDocument())
  })
})
