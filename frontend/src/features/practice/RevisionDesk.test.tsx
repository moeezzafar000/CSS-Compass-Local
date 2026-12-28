import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'

import type { ResultItem } from '@/api/attempts'
import { setCsrfToken } from '@/api/client'
import { apiError, json, mockApi } from '@/test/renderApp'
import { WrittenFeedback } from './WrittenFeedback'

const item: ResultItem = {
  type: 'DESCRIPTIVE',
  question_id: 'q1',
  item_status: 'FEEDBACK_READY',
  method: 'WRITTEN',
  prompt: 'Explain the Lahore Resolution.',
  options: null,
  selected_option_id: null,
  mark: null,
  max_mark: 20,
  answer_text: 'In 1957.',
  next_step: 'Recheck the year.',
  passages: [
    {
      quote: 'In 1957.',
      start: 0,
      end: 8,
      heading: 'Check this claim',
      advice: 'Recheck the year.',
    },
  ],
  feedback: [],
}

function setup() {
  setCsrfToken('test')
  render(
    <MemoryRouter>
      <WrittenFeedback item={item} index={1} attemptId="one" />
    </MemoryRouter>,
  )
  return userEvent.setup()
}

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

it('compares privately and clears stale suggestions without replacing the submitted answer', async () => {
  const call = mockApi({
    'POST /attempts/one/questions/q1/preview': () =>
      json({
        change: 'Check the revision.',
        next_step: 'Explain the demand.',
        passages: [],
        resource_links: [],
      }),
  })
  const user = setup()
  await user.click(screen.getByRole('tab', { name: 'Feedback' }))
  await user.keyboard('{ArrowRight}')
  const input = screen.getByRole('textbox', { name: 'Working draft' })
  const compare = screen.getByRole('button', { name: 'Check my revision' })
  expect(compare).toBeDisabled()
  await user.clear(input)
  await user.type(input, 'In 1940.')
  await user.click(compare)
  expect(await screen.findByText('Explain the demand.')).toBeVisible()
  expect(call).toHaveBeenCalledTimes(1)
  expect(JSON.parse(String(call.mock.calls[0]?.[1]?.body))).toEqual({ draft: 'In 1940.' })
  await user.type(input, ' More')
  expect(screen.queryByText('Explain the demand.')).toBeNull()
  await user.click(screen.getByRole('tab', { name: 'Feedback' }))
  expect(screen.getByTestId('evidence-mark')).toHaveTextContent('In 1957.')
  await user.click(screen.getByRole('tab', { name: 'Compare a revision' }))
  expect(input).toHaveValue('In 1940. More')
  await user.click(screen.getByRole('button', { name: 'Restore original' }))
  expect(input).toHaveValue('In 1957.')
})
it('keeps the draft after an unavailable model and does not invent a score', async () => {
  mockApi({
    'POST /attempts/one/questions/q1/preview': () =>
      apiError(503, 'MODEL_UNAVAILABLE', 'Try again later.'),
  })
  const user = setup()
  await user.click(screen.getByRole('tab', { name: 'Compare a revision' }))
  const input = screen.getByRole('textbox')
  await user.type(input, ' Revised.')
  await user.click(screen.getByRole('button', { name: 'Check my revision' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Try again later.')
  expect(input).toHaveValue('In 1957. Revised.')
  expect(screen.queryByText(/0 \/ 20/)).toBeNull()
})
