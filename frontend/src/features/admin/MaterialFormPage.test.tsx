import { screen } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setCsrfToken } from '@/api/client'
import { ADMIN, MATERIAL, MATERIAL_DETAIL, page, SOURCE, SUBJECT, TOPIC } from '@/test/adminData'
import { CATALOGUE, pickPlacement } from '@/test/catalogue'
import { apiError, json, mockApi, renderApp } from '@/test/renderApp'

beforeEach(() => setCsrfToken('tok'))
afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

const me = () => json(ADMIN)
const LIST = 'GET /admin/materials?page=1&page_size=20'
const created = () => json({ id: 'm9', revision: 1, status: 'DRAFT' }, 201)

async function fillRequired(user: UserEvent) {
  await user.type(await screen.findByLabelText('Title'), 'New notes')
  await pickPlacement(user)
}

function bodyOf(fetchMock: ReturnType<typeof mockApi>, method: string) {
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === method)!
  return JSON.parse(call[1]!.body as string)
}

const READ = 'GET /admin/materials/m1'
const detail = () => json(MATERIAL_DETAIL)

async function openEditor(user: UserEvent) {
  await user.click(await screen.findByRole('link', { name: `Edit: ${MATERIAL.title}` }))
  await screen.findByLabelText('Title')
}

describe('material form', () => {
  it('validates before sending', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')

    await user.click(await screen.findByRole('button', { name: 'Create draft' }))

    expect(screen.getByText('Enter a title.')).toBeInTheDocument()
    expect(screen.getByText('Add a PDF or some body text.')).toBeInTheDocument()
  })

  it('asks for the year of a past paper before sending', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')
    await fillRequired(user)
    await user.type(screen.getByLabelText('Body (Markdown)'), 'Paper text')
    await user.selectOptions(screen.getByLabelText('Type'), 'PAPER')

    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    expect(screen.getByText('Enter the examination year of the paper.')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })

  it('shows the fields for the chosen type', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')

    await user.selectOptions(await screen.findByLabelText('Type'), 'VIDEO')

    expect(screen.getByLabelText('Video URL')).toBeInTheDocument()
    expect(screen.queryByLabelText('Body (Markdown)')).not.toBeInTheDocument()
  })

  it('uploads a PDF and creates the draft with its file key', async () => {
    const fileKey = 'f'.repeat(32)
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/files': () => json({ file_key: fileKey, size_bytes: 8, sha256: 'x' }, 201),
      'POST /admin/materials': created,
      [LIST]: () => json(page([])),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')
    await fillRequired(user)

    const file = new File(['%PDF-1.7'], 'paper.pdf', { type: 'application/pdf' })
    await user.upload(screen.getByLabelText('PDF file (10 MiB or smaller)'), file)
    expect(await screen.findByText(/PDF uploaded/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Create draft' }))

    expect(await screen.findByText('Draft material created.')).toBeInTheDocument()
    const upload = fetchMock.mock.calls.find(([url]) => url.endsWith('/admin/files'))![1]!
    expect(upload.body).toBeInstanceOf(FormData)
    expect(upload.headers).not.toHaveProperty('Content-Type')
    const create = fetchMock.mock.calls.find(([url]) => url.endsWith('/admin/materials'))!
    expect(JSON.parse(create[1]!.body as string)).toEqual({
      type: 'NOTE',
      title: 'New notes',
      subject_id: SUBJECT,
      topic_ids: [TOPIC],
      source_id: SOURCE,
      year: null,
      file_key: fileKey,
    })
  })

  it('tells the admin when no text could be read from the PDF', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/files': () =>
        json({ file_key: 'f'.repeat(32), size_bytes: 8, sha256: 'x', text_chars: 0 }, 201),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')
    await fillRequired(user)
    const file = new File(['%PDF-1.7'], 'scan.pdf', { type: 'application/pdf' })
    await user.upload(screen.getByLabelText('PDF file (10 MiB or smaller)'), file)
    expect(await screen.findByText(/No text could be read from this PDF/)).toBeInTheDocument()
  })

  it('shows the server 422 next to the field', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/materials': () =>
        apiError(422, 'VALIDATION_FAILED', 'x', {
          fields: [{ path: 'file_key', issue: 'unknown_file' }],
        }),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')
    await fillRequired(user)
    await user.type(screen.getByLabelText('Body (Markdown)'), 'Text')
    await user.click(screen.getByRole('button', { name: 'Create draft' }))

    expect(
      await screen.findByText('The uploaded file was not found. Upload it again.'),
    ).toBeInTheDocument()
  })

  it('loads the saved content, also when visited directly', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      [READ]: () => json({ ...MATERIAL_DETAIL, has_file: true }),
    })
    renderApp('/admin/materials/m1/edit')

    expect(await screen.findByLabelText('Body (Markdown)')).toHaveValue('Saved body')
    expect(screen.getByLabelText('Canonical URL (optional)')).toHaveValue(
      'https://example.com/source',
    )
    expect(screen.getByText(/A PDF is attached/)).toBeInTheDocument()
  })

  it('loads the saved video address', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      [READ]: () =>
        json({
          ...MATERIAL_DETAIL,
          type: 'VIDEO',
          body_markdown: null,
          video_url: 'https://example.com/v',
        }),
    })
    renderApp('/admin/materials/m1/edit')
    expect(await screen.findByLabelText('Video URL')).toHaveValue('https://example.com/v')
  })

  it('sends only what changed, with null for a cleared value', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      [LIST]: () => json(page([MATERIAL])),
      [READ]: detail,
      'PATCH /admin/materials/m1': () => json({ id: 'm1', revision: 4, status: 'DRAFT' }),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials')
    await openEditor(user)

    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Nothing has changed.')

    await user.clear(screen.getByLabelText('Title'))
    await user.type(screen.getByLabelText('Title'), 'Renamed')
    await user.clear(screen.getByLabelText('Year (optional)'))
    await user.clear(screen.getByLabelText('Canonical URL (optional)'))
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText('Material saved as a draft.')).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'PATCH')).toEqual({
      expected_revision: 3,
      title: 'Renamed',
      year: null,
      canonical_url: null,
    })
  })

  it('creates a book with an author and chapters, and leaves blank rows out (FR-062)', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/materials': created,
      [LIST]: () => json(page([])),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')
    await fillRequired(user)
    await user.selectOptions(screen.getByLabelText('Type'), 'BOOK')
    await user.type(screen.getByLabelText('Body (Markdown)'), 'Reading notes')
    await user.type(screen.getByLabelText('Author (optional)'), '  Synthetic Author ')
    await user.click(screen.getByRole('button', { name: 'Add chapter' }))
    await user.type(screen.getByLabelText('Chapter 1 title'), 'One')
    await user.type(screen.getByLabelText('Chapter 1 pages'), '1-9')
    await user.click(screen.getByRole('button', { name: 'Add chapter' }))
    await user.type(screen.getByLabelText('Chapter 2 title'), 'Two')
    await user.click(screen.getByRole('button', { name: 'Add chapter' })) // left blank
    await user.click(screen.getByRole('button', { name: 'Create draft' }))

    await screen.findByText('Draft material created.')
    const body = bodyOf(fetchMock, 'POST')
    expect(body.author).toBe('Synthetic Author')
    expect(body.chapters).toEqual([{ title: 'One', pages: '1-9' }, { title: 'Two' }])
  })

  it('sends no author or chapters when none were entered, and only a book has chapters', async () => {
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      'POST /admin/materials': created,
      [LIST]: () => json(page([])),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')
    await fillRequired(user)
    await user.type(screen.getByLabelText('Body (Markdown)'), 'Reading notes')
    expect(screen.queryByText('Chapters (optional)')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    await screen.findByText('Draft material created.')
    const body = bodyOf(fetchMock, 'POST')
    expect('author' in body).toBe(false)
    expect('chapters' in body).toBe(false)
  })

  it('refuses a chapter row with pages but no title, and a too-long author', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/new')
    await fillRequired(user)
    await user.selectOptions(screen.getByLabelText('Type'), 'BOOK')
    await user.type(screen.getByLabelText('Body (Markdown)'), 'Reading notes')
    await user.click(screen.getByRole('button', { name: 'Add chapter' }))
    await user.type(screen.getByLabelText('Chapter 1 pages'), '5')
    await user.click(screen.getByLabelText('Author (optional)'))
    await user.paste('x'.repeat(201))
    await user.click(screen.getByRole('button', { name: 'Create draft' }))
    expect(screen.getByText(/Every chapter needs a title/)).toBeInTheDocument()
    expect(screen.getByText('The author is at most 200 characters.')).toBeInTheDocument()
  })

  it('loads a saved book and sends null to clear its author and chapters', async () => {
    const book = {
      ...MATERIAL,
      type: 'BOOK',
      author: 'Old Author',
      chapters: [{ title: 'One', pages: '1-9' }],
    }
    const fetchMock = mockApi({
      ...CATALOGUE,
      'GET /me': me,
      [LIST]: () => json(page([book])),
      [READ]: () => json({ ...MATERIAL_DETAIL, ...book }),
      'PATCH /admin/materials/m1': () => json({ id: 'm1', revision: 4, status: 'DRAFT' }),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials')
    await openEditor(user)
    expect(screen.getByLabelText('Author (optional)')).toHaveValue('Old Author')
    expect(screen.getByLabelText('Chapter 1 title')).toHaveValue('One')
    expect(screen.getByLabelText('Chapter 1 pages')).toHaveValue('1-9')

    await user.clear(screen.getByLabelText('Author (optional)'))
    await user.click(screen.getByRole('button', { name: 'Remove chapter 1' }))
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    await screen.findByText('Material saved as a draft.')
    expect(bodyOf(fetchMock, 'PATCH')).toEqual({
      expected_revision: 3,
      author: null,
      chapters: null,
    })
  })

  it('does not let the only content be cleared', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      [READ]: detail,
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/m1/edit')

    await user.clear(await screen.findByLabelText('Body (Markdown)'))
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(screen.getByText('Add a PDF or some body text.')).toBeInTheDocument()
  })

  it('reloads the latest copy after a revision conflict', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      [READ]: [detail, () => json({ ...MATERIAL_DETAIL, title: 'Their title', revision: 4 })],
      'PATCH /admin/materials/m1': () =>
        apiError(409, 'REVISION_CONFLICT', 'Someone else changed this item.'),
    })
    const user = userEvent.setup()
    renderApp('/admin/materials/m1/edit')

    await user.type(await screen.findByLabelText('Title'), '!')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    await user.click(await screen.findByRole('button', { name: 'Discard my changes and reload' }))

    expect(await screen.findByDisplayValue('Their title')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('does not offer the form for a published material', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      [READ]: () => json({ ...MATERIAL_DETAIL, status: 'PUBLISHED' }),
    })
    renderApp('/admin/materials/m1/edit')

    expect(await screen.findByText(/Only draft or rejected/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save changes' })).not.toBeInTheDocument()
  })

  it('shows not found', async () => {
    mockApi({
      ...CATALOGUE,
      'GET /me': me,
      [READ]: () => apiError(404, 'NOT_FOUND'),
    })
    renderApp('/admin/materials/m1/edit')
    expect(await screen.findByRole('alert')).toHaveTextContent('This item was not found.')
  })
})
