import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type {
  RecommendationItem,
  RecommendationRecord,
  Recommendations,
} from '@/api/recommendations'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

import { whyText } from './whyText'

afterEach(() => vi.unstubAllGlobals())

const resource = {
  id: 'r1',
  type: 'NOTE' as const,
  title: 'Constitutional development notes',
  subject_id: 's1',
  topic_ids: ['t1'],
  year: null,
  has_file: false,
  bookmarked: false,
  rank: 0.8,
  inputs: { need: 0.6667, type_match: 1, not_opened: 1 },
}

const WEAK: RecommendationItem = {
  topic_id: 't1',
  topic_name: 'Constitutional development',
  subject_id: 's1',
  subject_name: 'Pakistan Affairs',
  practice: { subject_id: 's1', topic_ids: ['t1'] },
  reason: 'WEAK_TOPIC',
  label: 'NEEDS_PRACTICE',
  evidence_count: 4,
  method: 'OBJECTIVE',
  smoothed_score: 0.3333,
  s_rank: 0.3333,
  focus_question_type: null,
  resources: [resource],
}

const FRESH: RecommendationItem = {
  ...WEAK,
  topic_id: 't2',
  reason: 'NOT_PRACTISED',
  label: null,
  evidence_count: 0,
  method: null,
  smoothed_score: null,
  s_rank: 0.5,
  resources: [{ ...resource, id: 'r2', title: 'Water notes', rank: null, inputs: null }],
}

function body(items: RecommendationItem[], cold = false): Recommendations {
  return {
    rule_version: 'M04-R1',
    cold_start: cold,
    message: 'Based on your marks.',
    items,
    snapshot_id: 'rec1',
    recorded_at: '2026-12-27T09:00:00Z',
  }
}

const me = () => json(ME)

describe('whyText', () => {
  it('never shows a score when there is no evidence', () => {
    expect(whyText(FRESH)).toMatch(/no marked practice/)
    expect(whyText(FRESH)).not.toMatch(/0%/)
  })
  it('explains the evidence without a private ranking', () => {
    expect(whyText(WEAK)).toContain('worth revisiting')
  })
})

describe('RecommendationsPage', () => {
  it('lists suggestions with labels and resources', async () => {
    mockApi({
      'GET /me': me,
      'GET /me/recommendations': () => json(body([WEAK, FRESH])),
    })
    renderApp('/recommendations')
    expect(await screen.findByText('Weak area')).toBeInTheDocument()
    expect(screen.getByText('Not practised yet')).toBeInTheDocument()
    expect(screen.getByText('Water notes')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Study next' })).toBeInTheDocument()
  })

  it('hides a dismissed suggestion', async () => {
    mockApi({
      'GET /me': me,
      'GET /me/recommendations': () => json(body([WEAK, FRESH])),
    })
    renderApp('/recommendations')
    await screen.findByText('Weak area')
    await userEvent.click(screen.getAllByRole('button', { name: 'Not now' })[0])
    await waitFor(() => expect(screen.queryByText('Weak area')).not.toBeInTheDocument())
    expect(screen.getByText('Water notes')).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    mockApi({ 'GET /me': me, 'GET /me/recommendations': () => json(body([])) })
    renderApp('/recommendations')
    expect(await screen.findByText(/No study material is published/)).toBeInTheDocument()
  })

  it('shows an error and no suggestions when the server is unavailable', async () => {
    mockApi({
      'GET /me': me,
      'GET /me/recommendations': () => apiError(503, 'DEPENDENCY_UNAVAILABLE', 'down'),
    })
    renderApp('/recommendations')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByText('Suggested for this week')).not.toBeInTheDocument()
  })

  it('keeps admins out', async () => {
    mockApi({ 'GET /me': () => json({ ...ME, role: 'ADMIN' }) })
    renderApp('/recommendations')
    await waitFor(() => expect(screen.queryByText('What to study next')).not.toBeInTheDocument())
  })
})

const RECORD: RecommendationRecord = {
  id: 'rec1',
  created_at: '2026-12-20T09:00:00Z',
  rule_version: 'M04-R1',
  schema_version: 1,
  cold_start: false,
  message: 'Based on your latest marks on distinct questions.',
  scope: { subject_id: null, question_type: null, from: null, to: null },
  items: [
    {
      position: 1,
      topic_id: 't1',
      topic_name: 'Constitutional development',
      subject_id: 's1',
      subject_name: 'Pakistan Affairs',
      reason: 'WEAK_TOPIC',
      label: 'NEEDS_PRACTICE',
      method: 'OBJECTIVE',
      evidence_count: 4,
      smoothed_score: 0.3333,
      s_rank: 0.3333,
      focus_question_type: null,
      practice: { subject_id: 's1', topic_ids: ['t1'] },
      evidence: [
        { attempt_id: 'a1', evaluation_revision: 1, question_id: 'q1' },
        { attempt_id: 'a2', evaluation_revision: 1, question_id: 'q2' },
      ],
      resources: [
        {
          resource_id: 'r1',
          type: 'NOTE',
          revision: 1,
          rank: 0.8,
          inputs: { need: 0.6667, type_match: 1, not_opened: 1 },
          available: true,
          title: 'Constitutional development notes',
          changed: false,
        },
        {
          resource_id: 'r2',
          type: 'NOTE',
          revision: 1,
          rank: 0.7,
          inputs: { need: 0.6667, type_match: 1, not_opened: 0 },
          available: false,
          title: null,
          changed: false,
        },
      ],
    },
  ],
}

describe('recommendation records (A1.19)', () => {
  it('links the answer to its saved record', async () => {
    mockApi({
      'GET /me': me,
      'GET /me/recommendations': () => json(body([WEAK])),
    })
    renderApp('/recommendations')
    const link = await screen.findByRole('link', { name: 'Open this record' })
    expect(link).toHaveAttribute('href', '/recommendations/records/rec1')
    expect(screen.getByRole('link', { name: 'Earlier suggestions' })).toBeInTheDocument()
  })

  it('does not offer a record that was not stored', async () => {
    mockApi({
      'GET /me': me,
      'GET /me/recommendations': () => json({ ...body([WEAK]), snapshot_id: null }),
    })
    renderApp('/recommendations')
    await screen.findByText('Weak area')
    expect(screen.queryByRole('link', { name: 'Open this record' })).not.toBeInTheDocument()
  })

  it('shows the stored reason and hides a withdrawn resource', async () => {
    mockApi({
      'GET /me': me,
      'GET /me/recommendations/records/rec1': () => json(RECORD),
    })
    renderApp('/recommendations/records/rec1')
    expect(await screen.findByText(/worth revisiting/)).toBeInTheDocument()
    expect(screen.getByText(/Counted 2 marked answers/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Constitutional development notes' })).toHaveAttribute(
      'href',
      '/study/materials/r1',
    )
    expect(screen.getByText('No longer available')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /notes/ })).toHaveLength(1)
  })

  it('lists earlier records and says so when there are none', async () => {
    const summary = {
      id: 'rec1',
      created_at: RECORD.created_at,
      rule_version: 'M04-R1',
      cold_start: false,
      message: RECORD.message,
      scope: RECORD.scope,
      suggestions: 3,
    }
    mockApi({
      'GET /me': me,
      'GET /me/recommendations/records?page=1&page_size=20': () =>
        json({ items: [summary], page: 1, page_size: 20, total: 1 }),
    })
    renderApp('/recommendations/records')
    expect(await screen.findByText(/3 suggestions/)).toBeInTheDocument()
  })

  it('shows a kind empty state when nothing is saved', async () => {
    mockApi({
      'GET /me': me,
      'GET /me/recommendations/records?page=1&page_size=20': () =>
        json({ items: [], page: 1, page_size: 20, total: 0 }),
    })
    renderApp('/recommendations/records')
    expect(await screen.findByText(/Nothing is saved yet/)).toBeInTheDocument()
  })
})
