import type {
  Chapter,
  MaterialCreate,
  MaterialDetail,
  MaterialUpdate,
  ResourceType,
} from '@/api/admin'

import {
  BODY_MAX,
  TITLE_MAX,
  checkId,
  checkTopics,
  checkUrl,
  parseList,
  type Errors,
} from './validation'

export const AUTHOR_MAX = 200
export const CHAPTER_PAGES_MAX = 40
export const CHAPTERS_MAX = 60

export interface ChapterValue {
  title: string
  pages: string
}

export interface MaterialValues {
  type: ResourceType
  title: string
  subject_id: string
  topic_ids: string
  source_id: string
  year: string
  file_key: string
  body_markdown: string
  video_url: string
  canonical_url: string
  /** FR-060, optional for every type. Blank: none is stored. */
  author: string
  /** FR-062, BOOK only. Rows with nothing in them are ignored. */
  chapters: ChapterValue[]
}

export function initialValues(saved?: MaterialDetail): MaterialValues {
  return {
    type: saved?.type ?? 'NOTE',
    title: saved?.title ?? '',
    subject_id: saved?.subject_id ?? '',
    topic_ids: saved?.topic_ids.join(', ') ?? '',
    source_id: saved?.source_id ?? '',
    year: saved?.year ? String(saved.year) : '',
    // Only a newly uploaded file: the server never sends the saved key.
    file_key: '',
    body_markdown: saved?.body_markdown ?? '',
    video_url: saved?.video_url ?? '',
    canonical_url: saved?.canonical_url ?? '',
    author: saved?.author ?? '',
    chapters: (saved?.chapters ?? []).map((c) => ({ title: c.title, pages: c.pages ?? '' })),
  }
}

/** `hasFile`: a PDF is already attached to the material being edited. */
export function validateMaterial(values: MaterialValues, hasFile = false): Errors {
  const errors: Errors = {}
  const title = values.title.trim()
  if (!title) errors.title = 'Enter a title.'
  else if (title.length > TITLE_MAX) errors.title = `Title must be at most ${TITLE_MAX} characters.`
  checkId(errors, 'subject_id', values.subject_id, 'Choose a subject.')
  checkId(errors, 'source_id', values.source_id, 'Choose a source.')
  checkTopics(errors, values.topic_ids)
  if (values.year.trim()) {
    const year = Number(values.year)
    if (!Number.isInteger(year) || year < 1950 || year > 2100)
      errors.year = 'Enter a year from 1950 to 2100.'
  } else if (values.type === 'PAPER') {
    errors.year = 'Enter the examination year of the paper.' // FR-007: papers are browsed by year
  }
  validateBookDetails(values, errors)
  if (values.body_markdown.length > BODY_MAX) errors.body_markdown = 'The body is too long.'
  checkUrl(errors, 'video_url', values.video_url)
  checkUrl(errors, 'canonical_url', values.canonical_url)
  if (values.type === 'VIDEO') {
    if (!values.video_url.trim()) errors.video_url = 'Enter the video address.'
  } else if (values.type === 'ARTICLE') {
    if (!values.canonical_url.trim()) errors.canonical_url = 'Enter the article address.'
  } else if (!hasFile && !values.file_key && !values.body_markdown.trim()) {
    errors.body_markdown = 'Add a PDF or some body text.'
  }
  return errors
}

/** The chapters the form describes: filled rows only, `pages` left out when blank. */
export function chapterList(values: MaterialValues): Chapter[] {
  if (values.type !== 'BOOK') return []
  return values.chapters
    .filter((row) => row.title.trim() || row.pages.trim())
    .map((row) => ({
      title: row.title.trim(),
      ...(row.pages.trim() ? { pages: row.pages.trim() } : {}),
    }))
}

function validateBookDetails(values: MaterialValues, errors: Errors): void {
  if (values.author.trim().length > AUTHOR_MAX)
    errors.author = `The author is at most ${AUTHOR_MAX} characters.`
  const rows = chapterList(values)
  if (rows.length > CHAPTERS_MAX) errors.chapters = `A book has at most ${CHAPTERS_MAX} chapters.`
  else if (rows.some((row) => !row.title))
    errors.chapters = 'Every chapter needs a title. Remove a row you do not need.'
  else if (rows.some((row) => row.title.length > TITLE_MAX))
    errors.chapters = `A chapter title is at most ${TITLE_MAX} characters.`
  else if (rows.some((row) => (row.pages?.length ?? 0) > CHAPTER_PAGES_MAX))
    errors.chapters = `Pages are at most ${CHAPTER_PAGES_MAX} characters, such as 45-67.`
}

/** The content fields that apply to the type, with null for a blank one. */
function contentFields(values: MaterialValues) {
  const canonical_url = values.canonical_url.trim() || null
  if (values.type === 'VIDEO') return { video_url: values.video_url.trim() || null, canonical_url }
  // Not trimmed: leading spaces mean something in Markdown.
  const body_markdown = values.body_markdown.trim() ? values.body_markdown : null
  return { body_markdown, canonical_url }
}

function baseFields(values: MaterialValues) {
  return {
    title: values.title.trim(),
    subject_id: values.subject_id.trim().toLowerCase(),
    topic_ids: parseList(values.topic_ids.toLowerCase()),
    source_id: values.source_id.trim().toLowerCase(),
    year: values.year.trim() ? Number(values.year) : null,
    author: values.author.trim() || null,
    chapters: chapterList(values).length > 0 ? chapterList(values) : null,
  }
}

function newFile(values: MaterialValues) {
  return values.type !== 'VIDEO' && values.file_key ? { file_key: values.file_key } : {}
}

export function toCreate(values: MaterialValues): MaterialCreate {
  const content = Object.fromEntries(
    Object.entries(contentFields(values)).filter(([, value]) => value !== null),
  )
  const { author, chapters, ...base } = baseFields(values)
  // Left out when blank, so the server stores nothing for a detail nobody entered.
  return {
    type: values.type,
    ...base,
    ...(author ? { author } : {}),
    ...(chapters ? { chapters } : {}),
    ...content,
    ...newFile(values),
  }
}

/** API-27: only what changed. Returns null when nothing did. */
export function toUpdate(values: MaterialValues, saved: MaterialDetail): MaterialUpdate | null {
  const fields = (v: MaterialValues) => ({ ...baseFields(v), ...contentFields(v) })
  const before: Record<string, unknown> = fields(initialValues(saved))
  const changed = Object.fromEntries(
    Object.entries(fields(values)).filter(
      ([name, value]) => JSON.stringify(value) !== JSON.stringify(before[name]),
    ),
  )
  const changes = { ...changed, ...newFile(values) }
  if (Object.keys(changes).length === 0) return null
  return { expected_revision: saved.revision, ...changes }
}
