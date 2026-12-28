import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { ADMIN } from '@/test/adminData'
import { json, mockApi, renderApp } from '@/test/renderApp'

beforeEach(() => setCsrfToken('tok'))
afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const SUBJECTS = {
  items: [
    {
      id: 's1',
      code: 'PA',
      name: 'Pakistan Affairs',
      group: 'COMPULSORY',
      display_order: 1,
      available_content_count: 0,
    },
  ],
}
const HELD = {
  subject_id: 's1',
  year: 2021,
  status: 'RECORDED',
  expected_questions: 8,
  reason: null,
  updated_at: '2026-12-28T00:00:00Z',
}

describe('PaperInventoryPage (D53)', () => {
  it('lists papers and records a missing one with its reason', async () => {
    const sent: unknown[] = []
    let records = [HELD]
    mockApi({
      'GET /me': () => json(ADMIN),
      'GET /subjects': () => json(SUBJECTS),
      'GET /admin/paper-inventory/s1': () => json(records),
      'PUT /admin/paper-inventory/s1/2019': (init) => {
        const body = JSON.parse(init.body as string)
        sent.push(body)
        const saved = { ...HELD, year: 2019, ...body }
        records = [saved, HELD]
        return json(saved)
      },
    })
    renderApp('/admin/paper-inventory')
    expect(await screen.findByText('Held, 8 questions in the paper')).toBeInTheDocument()
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Year'), '2019')
    await user.selectOptions(screen.getByLabelText('Status'), 'UNAVAILABLE')
    const save = screen.getByRole('button', { name: 'Save paper' })
    expect(save).toBeDisabled() // a missing paper needs a reason
    await user.type(screen.getByLabelText('Reason'), 'Not on the FPSC site')
    await user.click(save)
    expect(await screen.findByText('Not available: Not on the FPSC site')).toBeInTheDocument()
    expect(sent).toEqual([
      { status: 'UNAVAILABLE', expected_questions: null, reason: 'Not on the FPSC site' },
    ])
  })
})
