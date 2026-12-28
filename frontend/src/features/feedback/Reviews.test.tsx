import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { json, ME, mockApi, renderApp } from '@/test/renderApp'
import { setCsrfToken } from '@/api/client'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})
it('shows feedback mode and separates missing years before a pilot starts', async () => {
  mockApi({
    'GET /me': () => json(ME),
    'GET /practice/inventory': () =>
      json({
        model_enabled: true,
        subjects: [
          {
            code: 'CA',
            subject: 'Current Affairs',
            years: [2023],
            missing: [2022],
            notes: 3,
            exercises: 0,
            mcqs: 4,
            writing: 1,
            pilot: 1,
          },
        ],
        choices: [
          {
            question_id: 'q',
            subject_id: 's',
            subject: 'Current Affairs',
            year: 2023,
            number: 4,
            title: 'Water stress',
            kind: 'DESCRIPTIVE',
          },
        ],
      }),
  })
  renderApp('/practice/pilot')
  expect(await screen.findByText('Water stress')).toBeInTheDocument()
  expect(screen.getByText(/AI practice marks · Evidence highlights/)).toBeInTheDocument()
  expect(screen.getByText('Missing · 2022')).toBeInTheDocument()
})
it('uses a blind queue and displays the answer only after claim', async () => {
  const row = {
    id: 'r',
    kind: 'ESSAY',
    state: 'WAITING',
    created_at: '2026-12-28T12:00:00Z',
    revision: 1,
  }
  const assigned = {
    ...row,
    revision: 2,
    state: 'ASSIGNED',
    criteria: ['Thesis'],
    answer: 'A private sentence.',
    version: 1,
    history: [],
  }
  mockApi({
    'GET /me': () => json({ ...ME, role: 'ADMIN', reviewer_capability: true }),
    'GET /answer-reviews': [() => json([row]), () => json([assigned])],
    'POST /answer-reviews/r/claim': () => json(assigned),
  })
  renderApp('/admin/answer-reviews')
  const claim = await screen.findByRole('button', { name: 'Assign to me' })
  expect(screen.queryByText(assigned.answer)).toBeNull()
  setCsrfToken('token')
  await userEvent.click(claim)
  expect(await screen.findByText(assigned.answer)).toBeInTheDocument()
  expect(screen.getByLabelText('Exact quotation from the answer')).toBeInTheDocument()
})
