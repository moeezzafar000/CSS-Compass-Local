import { screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { ConceptReview, RecommendationRecord, Recommendations } from '@/api/recommendations'
import { json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => vi.unstubAllGlobals())

const LINKED: ConceptReview = {
  reason: 'CONCEPT_NOT_DETECTED',
  message:
    'The checker did not detect this point in your latest answer to this question. This is advisory feedback on key points, not a mark, and it does not prove the point was missing.',
  question_id: 'q1',
  question_prompt: 'Discuss the significance of the Lahore Resolution (1940).',
  subject_id: 's1',
  subject_name: 'Pakistan Affairs',
  topic_ids: ['t1'],
  concept_id: 'c3',
  concept_description: 'Explains the shift from safeguards to self-determination',
  attempt_id: 'att1',
  evaluation_revision: 1,
  answered_at: '2026-12-27T09:00:00Z',
  resources: [
    {
      id: 'n1',
      type: 'NOTE',
      title: 'From safeguards to self-determination, 1906–1940',
      subject_id: 's1',
      topic_ids: ['t1'],
    },
  ],
  no_resource_available: false,
}

const UNLINKED: ConceptReview = {
  ...LINKED,
  concept_id: 'c2',
  concept_description: 'Bicameral legislature',
  resources: [],
  no_resource_available: true,
}

function body(reviews?: ConceptReview[]): Recommendations {
  return {
    rule_version: 'M04-R1',
    cold_start: true,
    message: 'Starting suggestion.',
    items: [],
    snapshot_id: null,
    recorded_at: null,
    ...(reviews ? { concept_reviews: reviews } : {}),
  }
}

describe('Review these concepts (D40)', () => {
  it('links each missed point to its note and says it is not a mark', async () => {
    mockApi({
      'GET /me': () => json(ME),
      'GET /me/recommendations': () => json(body([LINKED, UNLINKED])),
    })
    renderApp('/recommendations')
    const section = await screen.findByRole('region', { name: 'Review these concepts' })
    const note = within(section).getByRole('link', {
      name: 'Review this concept: From safeguards to self-determination, 1906–1940',
    })
    expect(note).toHaveAttribute('href', '/study/materials/n1')
    expect(within(section).getAllByText(/not a mark/).length).toBeGreaterThan(0)
    expect(within(section).getByText('No approved note covers this point yet.')).toBeInTheDocument()
    expect(
      within(section).getAllByRole('link', { name: 'See the feedback on this answer' })[0],
    ).toHaveAttribute('href', '/practice/attempts/att1')
    expect(within(section).queryByText(/0%|score/i)).not.toBeInTheDocument()
  })

  it('shows nothing when there is no missed point or an older server sends none', async () => {
    mockApi({ 'GET /me': () => json(ME), 'GET /me/recommendations': () => json(body()) })
    renderApp('/recommendations')
    await screen.findByText(/Starting suggestion/)
    expect(screen.queryByText('Review these concepts')).not.toBeInTheDocument()
  })

  it('shows stored reviews in a record and hides a withdrawn note', async () => {
    const record: RecommendationRecord = {
      id: 'rec1',
      created_at: '2026-12-27T09:00:00Z',
      rule_version: 'M04-R1',
      schema_version: 2,
      cold_start: true,
      message: 'Starting suggestion.',
      scope: { subject_id: null, question_type: null, from: null, to: null },
      items: [],
      concept_reviews: [
        {
          position: 1,
          reason: 'CONCEPT_NOT_DETECTED',
          question_id: 'q1',
          subject_id: 's1',
          subject_name: 'Pakistan Affairs',
          concept_id: 'c3',
          concept_description: 'Explains the shift from safeguards to self-determination',
          attempt_id: 'att1',
          evaluation_revision: 1,
          resources: [
            {
              resource_id: 'n1',
              type: 'NOTE',
              revision: 1,
              rank: null,
              inputs: null,
              available: false,
              title: null,
              changed: false,
            },
          ],
        },
      ],
    }
    mockApi({
      'GET /me': () => json(ME),
      'GET /me/recommendations/records/rec1': () => json(record),
    })
    renderApp('/recommendations/records/rec1')
    expect(await screen.findByText('Concepts to review')).toBeInTheDocument()
    expect(screen.getByText('No longer available')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /safeguards/ })).not.toBeInTheDocument()
  })
})
