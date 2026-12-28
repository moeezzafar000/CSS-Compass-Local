import { screen, within } from '@testing-library/react'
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

const PA = {
  id: 's1',
  code: 'PA',
  name: 'Pakistan Affairs',
  group: 'COMPULSORY',
  syllabus_version: '2026',
  available_content_count: 0,
  display_order: 1,
}
const TOPIC = {
  id: 't1',
  subject_id: 's1',
  parent_id: null,
  code: 'PA-01',
  name: 'Ideology of Pakistan',
  available_content_count: 0,
}

describe('CataloguePage (FR-053, D54)', () => {
  it('adds a subject, a topic and a source, and renames a topic', async () => {
    const sent: Record<string, unknown[]> = {}
    const keep = (key: string) => (init: RequestInit) => {
      ;(sent[key] ??= []).push(JSON.parse(init.body as string))
      return key.startsWith('PATCH')
        ? new Response(null, { status: 204 })
        : json({ id: 'new' }, 201)
    }
    mockApi({
      'GET /me': () => json(ADMIN),
      'GET /subjects': () => json({ items: [PA] }),
      'GET /topics?subject_id=s1': () => json({ items: [TOPIC] }),
      'GET /admin/catalogue/sources': () => json([]),
      'POST /admin/catalogue/subjects': keep('POST subjects'),
      'POST /admin/catalogue/topics': keep('POST topics'),
      'POST /admin/catalogue/sources': keep('POST sources'),
      'PATCH /admin/catalogue/topics/t1': keep('PATCH topics'),
    })
    renderApp('/admin/catalogue')
    const user = userEvent.setup()

    const subject = await screen.findByRole('form', { name: 'Add a subject' })
    await user.type(within(subject).getByLabelText('Subject code'), 'gsa')
    await user.type(within(subject).getByLabelText('Subject name'), 'General Science')
    await user.type(within(subject).getByLabelText('Subject order'), '5')
    await user.click(within(subject).getByRole('button', { name: 'Add a subject' }))

    expect(
      await within(screen.getByRole('list', { name: 'Topics' })).findByText('Ideology of Pakistan'),
    ).toBeInTheDocument()
    const topic = screen.getByRole('form', { name: 'Add a topic' })
    await user.type(within(topic).getByLabelText('Topic code'), 'pa-02')
    await user.type(within(topic).getByLabelText('Topic name'), 'Freedom movement')
    await user.type(within(topic).getByLabelText('Topic order'), '2')
    await user.selectOptions(within(topic).getByLabelText('Part of'), 't1')
    await user.click(within(topic).getByRole('button', { name: 'Add a topic' }))

    const source = screen.getByRole('form', { name: 'Add a source' })
    const add = within(source).getByRole('button', { name: 'Add a source' })
    await user.type(within(source).getByLabelText('Publisher'), 'FPSC')
    await user.type(within(source).getByLabelText('Source title'), 'Syllabus notice')
    await user.type(within(source).getByLabelText('Date accessed'), '2026-12-01')
    expect(add).toBeDisabled() // BR-01: the permission basis is required
    await user.type(within(source).getByLabelText('Permission basis'), 'Public notice')
    await user.click(add)

    await user.click(screen.getByRole('button', { name: 'Rename Ideology of Pakistan' }))
    const box = screen.getByLabelText('New name for Ideology of Pakistan')
    await user.clear(box)
    await user.type(box, 'Ideology')
    await user.click(screen.getByRole('button', { name: 'Save name' }))

    await vi.waitFor(() => expect(sent['PATCH topics']).toEqual([{ name: 'Ideology' }]))
    expect(sent['POST subjects']).toEqual([
      { code: 'GSA', name: 'General Science', group: 'COMPULSORY', display_order: 5 },
    ])
    expect(sent['POST topics']).toEqual([
      {
        subject_id: 's1',
        code: 'PA-02',
        name: 'Freedom movement',
        display_order: 2,
        parent_id: 't1',
      },
    ])
    expect(sent['POST sources']).toEqual([
      {
        publisher: 'FPSC',
        title: 'Syllabus notice',
        source_kind: 'TEAM_AUTHORED',
        access_date: '2026-12-01',
        permission_basis: 'Public notice',
        url: null,
      },
    ])
  })
})
