import type {
  QuestionCreate,
  QuestionDetail,
  QuestionFields,
  QuestionType,
  QuestionUpdate,
} from '@/api/admin'

import { PROMPT_MAX, WORD_CAPS, checkId, checkTopics, parseList, type Errors } from './validation'

export interface OptionValue {
  id: string
  text: string
}

export interface QuestionValues {
  type: QuestionType
  prompt: string
  subject_id: string
  topic_ids: string
  source_id: string
  max_mark: string
  word_limit: string
  options: OptionValue[]
  correct: string
  /** MCQ only. Blank: none is stored (A1.14). */
  explanation: string
  accepted_answers: string
  /** SHORT only. Blank: numbers are compared exactly. */
  tolerance: string
  rubric_version_id: string
  model_answer: string
  /** M06 FR-031. Both blank for an ordinary question. */
  paper_year: string
  paper_no: string
}

export const PAPER_YEAR_MIN = 1950
export const PAPER_YEAR_MAX = 2100
export const PAPER_QUESTION_MAX = 99

export const EXPLANATION_MAX = 2000
export const OPTIONS_MIN = 2
export const OPTIONS_MAX = 6

export function usesRubric(type: QuestionType): boolean {
  return type !== 'MCQ' && type !== 'SHORT'
}

export function initialQuestion(detail?: QuestionDetail): QuestionValues {
  return {
    type: detail?.type ?? 'MCQ',
    prompt: detail?.prompt ?? '',
    subject_id: detail?.subject_id ?? '',
    topic_ids: detail?.topic_ids.join(', ') ?? '',
    source_id: detail?.source_id ?? '',
    max_mark: detail ? String(detail.max_mark) : '',
    word_limit: detail?.word_limit ? String(detail.word_limit) : '',
    options: detail?.options?.map((o) => ({ ...o })) ?? [
      { id: 'A', text: '' },
      { id: 'B', text: '' },
    ],
    correct: detail?.key.option_id ?? '',
    explanation: detail?.key.explanation ?? '',
    accepted_answers: detail?.key.accepted_answers?.join('\n') ?? '',
    tolerance: detail?.key.tolerance ? String(detail.key.tolerance) : '',
    rubric_version_id: detail?.rubric_version_id ?? '',
    model_answer: detail?.key.model_answer ?? '',
    paper_year: detail?.past_paper ? String(detail.past_paper.year) : '',
    paper_no: detail?.past_paper?.question_no ? String(detail.past_paper.question_no) : '',
  }
}

function wholeNumber(text: string, min: number, max: number): boolean {
  const value = Number(text)
  return /^\d+$/.test(text.trim()) && Number.isInteger(value) && value >= min && value <= max
}

/** Year and number go together; a saved past-paper question cannot lose them (the server agrees). */
function validatePastPaper(values: QuestionValues, hadPaper: boolean, errors: Errors): void {
  const year = values.paper_year.trim()
  const number = values.paper_no.trim()
  if (!year && !number) {
    if (hadPaper)
      errors.paper_year =
        'A past-paper question keeps its year. Withdraw it instead of removing it.'
    return
  }
  if (!wholeNumber(year, PAPER_YEAR_MIN, PAPER_YEAR_MAX))
    errors.paper_year = `Enter the examination year, ${PAPER_YEAR_MIN} to ${PAPER_YEAR_MAX}.`
  if (!wholeNumber(number, 1, PAPER_QUESTION_MAX))
    errors.paper_no = `Enter the question number, 1 to ${PAPER_QUESTION_MAX}.`
}

/** `saved`: the values the form opened with, to know whether the question is a past-paper one. */
export function validateQuestion(values: QuestionValues, saved?: QuestionValues): Errors {
  const errors: Errors = {}
  validatePastPaper(values, Boolean(saved?.paper_year), errors)
  const prompt = values.prompt.trim()
  if (!prompt) errors.prompt = 'Enter the question.'
  else if (prompt.length > PROMPT_MAX) errors.prompt = 'The question is too long.'
  checkId(errors, 'subject_id', values.subject_id, 'Choose a subject.')
  checkId(errors, 'source_id', values.source_id, 'Choose a source.')
  checkTopics(errors, values.topic_ids)
  const mark = Number(values.max_mark)
  if (!values.max_mark.trim() || !(mark > 0 && mark <= 100))
    errors.max_mark = 'Enter a mark above 0 and at most 100.'
  if (values.type === 'MCQ') validateOptions(values, errors)
  else validateWordLimit(values, errors)
  if (values.type === 'SHORT') {
    const answers = parseList(values.accepted_answers, /\n/)
    if (answers.length < 1 || answers.length > 10)
      errors.key = 'Enter 1 to 10 accepted answers, one per line.'
    else if (answers.some((a) => a.length > 500))
      errors.key = 'Each answer is at most 500 characters.'
    const tolerance = toleranceError(values.tolerance, answers)
    if (tolerance) errors.tolerance = tolerance
  }
  if (usesRubric(values.type)) {
    checkId(errors, 'rubric_version_id', values.rubric_version_id, 'Choose a rubric.')
    if (values.model_answer.length > PROMPT_MAX) errors.key = 'The model answer is too long.'
  }
  return errors
}

const NUMBER = /^-?\d+(?:[.,]\d+)*$/

/** An accepted answer that is one plain number ("3.1416", "1,947"), as the server reads it. */
export function singleNumber(answer: string): number | null {
  const text = answer.trim()
  return NUMBER.test(text) ? Number(text.replace(/,/g, '')) : null
}

/**
 * The same rules as the server (schemas/questions.py ShortKey): blank, or a positive number
 * below every non-zero numeric accepted answer, on a key that has at least one.
 */
export function toleranceError(text: string, answers: string[]): string | null {
  const raw = text.trim()
  if (!raw) return null
  const value = Number(raw)
  if (!/^\d*\.?\d+$/.test(raw) || !Number.isFinite(value) || value <= 0)
    return 'Enter a positive number, such as 0.01, or leave it blank for exact values.'
  const numbers = answers.map(singleNumber).filter((n): n is number => n !== null)
  if (numbers.length === 0)
    return 'A tolerance needs at least one accepted answer that is a single number.'
  const smallest = Math.min(...numbers.filter((n) => n !== 0).map(Math.abs))
  if (value >= smallest)
    return `The tolerance must be smaller than ${smallest}, or 0 would count as correct.`
  return null
}

function validateOptions(values: QuestionValues, errors: Errors): void {
  const ids = values.options.map((o) => o.id.trim())
  if (values.options.some((o) => !o.id.trim() || !o.text.trim()))
    errors.options = 'Every option needs a label and text.'
  else if (ids.some((id) => id.length > 20) || values.options.some((o) => o.text.length > 2000))
    errors.options = 'A label or option text is too long.'
  else if (new Set(ids).size !== ids.length) errors.options = 'Option labels must not repeat.'
  if (!values.options.some((o) => o.id === values.correct)) errors.key = 'Mark the correct option.'
  if (values.explanation.trim().length > EXPLANATION_MAX)
    errors.explanation = `The explanation is at most ${EXPLANATION_MAX} characters.`
}

function validateWordLimit(values: QuestionValues, errors: Errors): void {
  const cap = WORD_CAPS[values.type]
  const text = values.word_limit.trim()
  if (!text) {
    if (cap) errors.word_limit = `Enter a word limit of at most ${cap}.`
    return
  }
  const limit = Number(text)
  const max = cap ?? 3000
  if (!Number.isInteger(limit) || limit < 1 || limit > max)
    errors.word_limit = `Enter a whole number from 1 to ${max}.`
}

function toFields(values: QuestionValues): QuestionFields {
  const fields: QuestionFields = {
    prompt: values.prompt.trim(),
    subject_id: values.subject_id.trim().toLowerCase(),
    topic_ids: parseList(values.topic_ids.toLowerCase()),
    source_id: values.source_id.trim().toLowerCase(),
    max_mark: Number(values.max_mark),
    key: { model_answer: values.model_answer.trim() ? values.model_answer : null },
  }
  if (values.paper_year.trim() && values.paper_no.trim())
    fields.past_paper = {
      year: Number(values.paper_year),
      question_no: Number(values.paper_no),
    }
  if (values.type === 'MCQ') {
    fields.options = values.options.map((o) => ({ id: o.id.trim(), text: o.text.trim() }))
    const explanation = values.explanation.trim()
    fields.key = { option_id: values.correct.trim(), ...(explanation ? { explanation } : {}) }
    return fields
  }
  fields.word_limit = values.word_limit.trim() ? Number(values.word_limit) : null
  if (values.type === 'SHORT')
    fields.key = {
      accepted_answers: parseList(values.accepted_answers, /\n/),
      ...(values.tolerance.trim() ? { tolerance: Number(values.tolerance) } : {}),
    }
  else fields.rubric_version_id = values.rubric_version_id.trim().toLowerCase()
  return fields
}

export function toNewQuestion(values: QuestionValues): QuestionCreate {
  return { type: values.type, ...toFields(values) }
}

/** API-46: only what changed. Returns null when nothing did. */
export function toRevision(values: QuestionValues, detail: QuestionDetail): QuestionUpdate | null {
  const now = toFields(values)
  const before = toFields(initialQuestion(detail))
  const changed = new Set(
    (Object.keys(now) as (keyof QuestionFields)[]).filter(
      (name) => JSON.stringify(now[name]) !== JSON.stringify(before[name]),
    ),
  )
  if (changed.size === 0) return null
  // The MCQ key must name one of the options, so send the pair together.
  if (values.type === 'MCQ' && (changed.has('options') || changed.has('key')))
    changed.add('options').add('key')
  const changes = Object.fromEntries([...changed].map((name) => [name, now[name]]))
  return { expected_revision: detail.revision, ...changes }
}
