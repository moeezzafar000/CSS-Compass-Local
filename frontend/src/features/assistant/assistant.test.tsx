import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Guidance } from '@/api/assistant'
import { apiError, json, ME, mockApi, renderApp } from '@/test/renderApp'

afterEach(() => vi.unstubAllGlobals())

const SUBJECTS = {
  items: [
    {
      id: 's1',
      code: 'PA',
      name: 'Pakistan Affairs',
      group: 'COMPULSORY',
      syllabus_version: '2026',
      available_content_count: 1,
      display_order: 1,
    },
  ],
}
const TOPICS = {
  items: [
    {
      id: 't1',
      subject_id: 's1',
      parent_id: null,
      code: 'PA-01',
      name: 'Freedom movement',
      available_content_count: 1,
    },
  ],
}
const CITATION = { resource_id: 'r1', title: 'Lahore note', revision: 1, start: 0, end: 40 }
const OK: Guidance = {
  status: 'OK',
  mode: 'OUTLINE',
  output_label: 'Retrieved guidance',
  guidance: '1 approved passage from “Freedom movement” matched your question.',
  topic: { id: 't1', name: 'Freedom movement', subject_id: 's1', subject_name: 'Pakistan Affairs' },
  passages: [
    {
      ...CITATION,
      type: 'NOTE',
      excerpt: 'The Lahore Resolution was adopted in 1940.',
      score: 0.71,
    },
  ],
  citations: [CITATION],
  outline: {
    template_id: 'descriptive-answer',
    template_version: 1,
    title: 'Descriptive answer outline',
    note: 'A practice outline.',
    sections: [
      { heading: 'Introduction', guidance: 'Answer directly.', points: [] },
      {
        heading: 'Main points',
        guidance: 'One paragraph per point.',
        points: [{ text: 'It demanded independent states.', citation: CITATION }],
      },
    ],
  },
  suggestions: [],
  method: 'Sentence similarity within the topic.',
  retrieval: { threshold: 0.45, best_score: 0.71, model_hash: 'abc' },
}

const base = {
  'GET /me': () => json(ME),
  'GET /assistant/readings?topic_id=t1': () => json([{ resource_id: 'r1', title: 'Council address' }]),
  'GET /subjects': () => json(SUBJECTS),
  'GET /topics?subject_id=s1': () => json(TOPICS),
  'GET /auth/csrf': () => json({ csrf_token: 'tok' }),
}

async function chooseTopic(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole('option', { name: 'Pakistan Affairs' })
  await user.selectOptions(screen.getByLabelText('Subject'), 's1')
  await screen.findByRole('option', { name: 'Freedom movement' })
  await user.selectOptions(screen.getByLabelText('Topic'), 't1')
}

describe('AssistantPage', () => {
  it('lets a student choose an indexed title before submitting a question', async () => {
    mockApi(base)
    const user = userEvent.setup()
    renderApp('/assistant')
    await chooseTopic(user)
    await user.click(await screen.findByText('Searchable readings (1)'))
    await user.click(screen.getByRole('button', { name: 'Council address' }))
    expect(screen.getByLabelText('Your question')).toHaveValue('Council address')
    expect(screen.getByLabelText('Your question')).toHaveFocus()
  })

  it('sends the topic, question and mode, then shows labelled passages and the outline', async () => {
    const fetchMock = mockApi({ ...base, 'POST /assistant/guidance': () => json(OK) })
    const user = userEvent.setup()
    renderApp('/assistant')
    await chooseTopic(user)
    await user.click(screen.getByLabelText(/Outline/))
    await user.type(screen.getByLabelText('Your question'), 'What did it demand?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))

    expect(await screen.findByText('Retrieved guidance')).toBeInTheDocument()
    expect(screen.getByText('The Lahore Resolution was adopted in 1940.')).toBeInTheDocument()
    expect(screen.queryByText(/Match 0.71/)).not.toBeInTheDocument()
    expect(screen.getByText('“It demanded independent states.”')).toBeInTheDocument()
    expect(screen.queryByText(/Fixed outline, version/)).not.toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Source: Lahore note' })[0]).toHaveAttribute(
      'href',
      '/study/materials/r1',
    )
    const call = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/assistant/guidance'))!
    expect(JSON.parse(String(call[1]!.body))).toEqual({
      topic_id: 't1',
      query: 'What did it demand?',
      mode: 'OUTLINE',
    })
  })

  it('shows a note excerpt without its markdown heading and bold marks', async () => {
    const note = {
      ...OK.passages[0],
      excerpt: '# Who can legislate?\n\n**Article 142** (#1 rule, 2 * 3).',
    }
    mockApi({
      ...base,
      'POST /assistant/guidance': () => json({ ...OK, passages: [note], outline: null }),
    })
    const user = userEvent.setup()
    renderApp('/assistant')
    await chooseTopic(user)
    await user.type(screen.getByLabelText('Your question'), 'Who legislates?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))

    const quote = (await screen.findByText(/Who can legislate/)).closest('blockquote')!
    expect(quote.textContent).toBe('Who can legislate?\n\nArticle 142 (#1 rule, 2 * 3).')
  })

  it('shows an explicit insufficient-evidence state', async () => {
    const none: Guidance = {
      ...OK,
      status: 'NO_CONTEXT',
      mode: 'EXPLAIN',
      guidance: 'Not enough approved material matches your question.',
      passages: [],
      citations: [],
      outline: null,
    }
    mockApi({ ...base, 'POST /assistant/guidance': () => json(none) })
    const user = userEvent.setup()
    renderApp('/assistant')
    await chooseTopic(user)
    await user.type(screen.getByLabelText('Your question'), 'photosynthesis')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('Insufficient evidence')).toBeInTheDocument()
    expect(screen.queryByText('Passages from approved material')).not.toBeInTheDocument()
  })

  it('offers a catalogue link without quoting unindexed text', async () => {
    const none: Guidance = {
      ...OK,
      status: 'NO_CONTEXT',
      reading: { resource_id: 'ref1', title: 'Primary record' },
      mode: 'EXPLAIN',
      guidance: 'Not enough approved material matches your question.',
      passages: [],
      citations: [],
      outline: null,
    }
    mockApi({ ...base, 'POST /assistant/guidance': () => json(none) })
    const user = userEvent.setup()
    renderApp('/assistant')
    await chooseTopic(user)
    await user.type(screen.getByLabelText('Your question'), 'photosynthesis')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByRole('link', { name: /Open library source: Primary record/ })).toHaveAttribute(
      'href',
      '/study/materials/ref1',
    )
    expect(screen.queryByText('Passages from approved material')).not.toBeInTheDocument()
  })

  it('asks for a draft in Improve mode and shows revision suggestions', async () => {
    const improved: Guidance = {
      ...OK,
      mode: 'IMPROVE',
      suggestions: [
        {
          rule_id: 'writing:conclusion',
          title: 'Conclusion',
          message: 'End with a conclusion.',
          resource: null,
        },
        {
          rule_id: 'retrieval:point-not-found',
          title: 'Point from “Lahore note”',
          message: 'No part of your draft closely matches this point.',
          resource: CITATION,
        },
      ],
    }
    const fetchMock = mockApi({ ...base, 'POST /assistant/guidance': () => json(improved) })
    const user = userEvent.setup()
    renderApp('/assistant')
    await chooseTopic(user)
    await user.click(screen.getByLabelText(/Improve my draft/))
    await user.type(screen.getByLabelText('Your question'), 'Lahore Resolution')
    expect(screen.getByRole('button', { name: 'Ask' })).toBeDisabled()
    await user.type(screen.getByLabelText('Your draft'), 'Pakistan was created in 1947.')
    expect(screen.getByText(/5 of 600 words/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Ask' }))

    expect(await screen.findByText(/Use these prompts to revise/)).toBeInTheDocument()
    expect(screen.queryByText(/writing:|retrieval:/)).not.toBeInTheDocument()
    const call = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/assistant/guidance'))!
    expect(JSON.parse(String(call[1]!.body)).draft_text).toBe('Pakistan was created in 1947.')
  })

  it('blocks an over-long question before sending it', async () => {
    mockApi(base)
    const user = userEvent.setup()
    renderApp('/assistant')
    await chooseTopic(user)
    const field = screen.getByLabelText('Your question')
    await user.click(field)
    await user.paste('x'.repeat(1001))
    expect(screen.getByText('Keep it to 1000 characters.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ask' })).toBeDisabled()
  })

  it('explains the hourly limit and an unavailable model', async () => {
    mockApi({
      ...base,
      'POST /assistant/guidance': [
        () => apiError(429, 'RATE_LIMITED', 'slow down', { headers: { 'Retry-After': '600' } }),
        () => apiError(503, 'MODEL_UNAVAILABLE'),
      ],
    })
    const user = userEvent.setup()
    renderApp('/assistant')
    await chooseTopic(user)
    await user.type(screen.getByLabelText('Your question'), 'Lahore')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText(/limit of 20 questions an hour/)).toBeInTheDocument()
    expect(screen.getByText(/about 10 minutes/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    await waitFor(() =>
      expect(screen.getByText(/assistant is unavailable right now/)).toBeInTheDocument(),
    )
  })
})

it('scopes the search to a reading only on explicit follow-up and clears it on subject change', async () => {
  const answer = {
    ...OK,
    mode: 'EXPLAIN',
    lead: 'An excerpt',
    lead_citation: CITATION,
    outline: null,
  }
  const mock = mockApi({ ...base, 'POST /assistant/guidance': () => json(answer) })
  const user = userEvent.setup()
  renderApp('/assistant')
  await chooseTopic(user)
  const question = screen.getByLabelText('Your question')
  await user.type(question, 'What happened at Lahore?')
  await user.click(screen.getByRole('button', { name: 'Ask' }))
  await user.click(await screen.findByRole('button', { name: /Ask a follow-up/ }))
  expect(question).toHaveFocus()
  await user.type(question, 'Why was it significant?')
  await user.click(screen.getByRole('button', { name: 'Ask' }))
  await screen.findByText('Retrieved guidance')
  const calls = mock.mock.calls.filter(([url]) => String(url).endsWith('/assistant/guidance'))
  expect(JSON.parse(String(calls[1][1]!.body))).toMatchObject({
    query: 'Why was it significant?',
    context_resource_id: 'r1',
  })
  await user.selectOptions(screen.getByLabelText('Subject'), '')
  expect(screen.queryByText('Clear context')).not.toBeInTheDocument()
})
