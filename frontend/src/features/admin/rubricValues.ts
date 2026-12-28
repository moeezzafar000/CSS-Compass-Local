import type {
  CautionKind,
  RubricCreate,
  RubricDetail,
  RubricFields,
  RubricType,
  RubricUpdate,
} from '@/api/admin'

import { parseList, type Errors } from './validation'

/** Same limits as backend/app/schemas/rubrics.py. */
export const CONCEPTS_MIN = 4
export const CONCEPTS_MAX = 8
export const ALIASES_MAX = 10
export const RESOURCES_MAX = 5
export const RULES_MAX = 10
export const CRITERIA_MAX = 8
export const SOURCES_MAX = 10
export const SEMANTIC_SUBJECT_CODES = ['PA', 'CA']

const OBJECT_ID = /^[0-9a-fA-F]{24}$/

export function isSemantic(type: RubricType): boolean {
  return type === 'DESCRIPTIVE' || type === 'ANALYTICAL' || type === 'COMPREHENSION'
}

export interface RuleValue {
  id: string
  kind: CautionKind
  phrase: string
}

export interface ConceptValue {
  id: string
  description: string
  aliases: string // one per line
  weight: string
  resource_ids: string
  rules: RuleValue[]
}

export interface CriterionValue {
  id: string
  name: string
  max: string
  anchors: string[] // index = score
}

export interface RubricValues {
  question_type: RubricType
  title: string
  subject_id: string
  model_answer: string
  source_refs: string
  concepts: ConceptValue[]
  criteria: CriterionValue[]
}

function nextId(prefix: string, used: string[]): string {
  let n = 1
  while (used.includes(`${prefix}${n}`)) n += 1
  return `${prefix}${n}`
}

export function blankConcept(values: Pick<RubricValues, 'concepts'>): ConceptValue {
  return {
    id: nextId(
      'c',
      values.concepts.map((c) => c.id),
    ),
    description: '',
    aliases: '',
    weight: '1',
    resource_ids: '',
    rules: [],
  }
}

export function blankRule(values: Pick<RubricValues, 'concepts'>): RuleValue {
  const used = values.concepts.flatMap((c) => c.rules.map((r) => r.id))
  return { id: nextId('r', used), kind: 'NEGATION', phrase: '' }
}

export function blankCriterion(values: Pick<RubricValues, 'criteria'>): CriterionValue {
  return {
    id: nextId(
      'k',
      values.criteria.map((c) => c.id),
    ),
    name: '',
    max: '5',
    anchors: Array(6).fill(''),
  }
}

/** Resize the anchors to one per score 0..max, keeping what was typed. */
export function withMax(criterion: CriterionValue, max: string): CriterionValue {
  const top = Number(max)
  let anchors = criterion.anchors
  if (Number.isInteger(top) && top >= 1 && top <= 10) {
    anchors = Array.from({ length: top + 1 }, (_, i) => criterion.anchors[i] ?? '')
  }
  return { ...criterion, max, anchors }
}

export function initialRubric(detail?: RubricDetail): RubricValues {
  if (!detail) {
    const base: RubricValues = {
      question_type: 'DESCRIPTIVE',
      title: '',
      subject_id: '',
      model_answer: '',
      source_refs: '',
      concepts: [],
      criteria: [],
    }
    return { ...base, concepts: seedConcepts() }
  }
  return {
    question_type: detail.question_type,
    title: detail.title,
    subject_id: detail.subject_id,
    model_answer: detail.model_answer ?? '',
    source_refs: detail.source_refs.join(', '),
    concepts: detail.concepts.map((c) => ({
      id: c.id,
      description: c.description,
      aliases: c.aliases.join('\n'),
      weight: String(c.weight),
      resource_ids: c.resource_ids.join(', '),
      rules: c.caution_rules.map((r) => ({ ...r })),
    })),
    criteria: detail.human_criteria.map((c) => ({
      id: c.id,
      name: c.name,
      max: String(c.max),
      anchors: Array.from({ length: c.max + 1 }, (_, i) => c.anchors[String(i)] ?? ''),
    })),
  }
}

export function seedConcepts(): ConceptValue[] {
  const concepts: ConceptValue[] = []
  while (concepts.length < CONCEPTS_MIN) concepts.push(blankConcept({ concepts }))
  return concepts
}

/** Switching type: keep shared fields, drop what the new type may not have. */
export function changeType(values: RubricValues, type: RubricType): RubricValues {
  const next = { ...values, question_type: type }
  if (isSemantic(type)) {
    if (next.concepts.length === 0) next.concepts = seedConcepts()
  } else {
    next.concepts = []
    next.model_answer = ''
    if (next.criteria.length === 0) next.criteria = [blankCriterion(next)]
  }
  return next
}

export function validateRubric(values: RubricValues, subjectCode: string | undefined): Errors {
  const errors: Errors = {}
  const semantic = isSemantic(values.question_type)
  const title = values.title.trim()
  if (!title) errors.title = 'Enter a name.'
  else if (title.length > 200) errors.title = 'The name is at most 200 characters.'
  if (!values.subject_id) errors.subject_id = 'Choose a subject.'
  else if (semantic && !SEMANTIC_SUBJECT_CODES.includes(subjectCode ?? ''))
    errors.subject_id = 'Concept rubrics are only for Pakistan Affairs and Current Affairs.'
  checkIdList(errors, 'source_refs', values.source_refs, 1, SOURCES_MAX, 'source')
  if (semantic) {
    if (!values.model_answer.trim()) errors.model_answer = 'Enter the model answer.'
    else if (values.model_answer.length > 20_000)
      errors.model_answer = 'The model answer is too long.'
    validateConcepts(values, errors)
  }
  validateCriteria(values, errors, semantic)
  return errors
}

function checkIdList(
  errors: Errors,
  key: string,
  text: string,
  min: number,
  max: number,
  noun: string,
): void {
  const ids = parseList(text)
  if (ids.length < min) errors[key] = `Choose at least ${min} ${noun}.`
  else if (ids.length > max) errors[key] = `At most ${max} ${noun}s.`
  else if (!ids.every((id) => OBJECT_ID.test(id))) errors[key] = `Choose ${noun}s from the list.`
  else if (new Set(ids.map((id) => id.toLowerCase())).size !== ids.length)
    errors[key] = `${noun[0].toUpperCase()}${noun.slice(1)}s must not repeat.`
}

function validateConcepts(values: RubricValues, errors: Errors): void {
  const { concepts } = values
  if (concepts.length < CONCEPTS_MIN || concepts.length > CONCEPTS_MAX)
    errors.concepts = `A concept rubric needs ${CONCEPTS_MIN} to ${CONCEPTS_MAX} concepts.`
  concepts.forEach((concept, i) => {
    const key = (field: string) => `concepts.${i}.${field}`
    const description = concept.description.trim()
    if (!description) errors[key('description')] = 'Describe the expected point.'
    else if (description.length > 500) errors[key('description')] = 'At most 500 characters.'
    const aliases = parseList(concept.aliases, /\n/)
    if (aliases.length < 1 || aliases.length > ALIASES_MAX)
      errors[key('aliases')] = `Enter 1 to ${ALIASES_MAX} aliases, one per line.`
    else if (aliases.some((a) => a.length > 200))
      errors[key('aliases')] = 'Each alias is at most 200 characters.'
    else if (new Set(aliases.map((a) => a.toLowerCase())).size !== aliases.length)
      errors[key('aliases')] = 'Aliases must not repeat.'
    const weight = Number(concept.weight)
    if (!concept.weight.trim() || !(weight > 0 && weight <= 100))
      errors[key('weight')] = 'Enter a weight above 0 and at most 100.'
    if (concept.resource_ids.trim())
      checkIdList(errors, key('resource_ids'), concept.resource_ids, 1, RESOURCES_MAX, 'resource')
    if (concept.rules.length > RULES_MAX)
      errors[key('rules')] = `At most ${RULES_MAX} caution rules.`
    else if (concept.rules.some((r) => !r.phrase.trim() || r.phrase.trim().length > 200))
      errors[key('rules')] = 'Every caution rule needs a phrase of at most 200 characters.'
  })
}

function validateCriteria(values: RubricValues, errors: Errors, semantic: boolean): void {
  const { criteria } = values
  if (!semantic && criteria.length === 0) errors.criteria = 'Add at least one criterion.'
  else if (criteria.length > CRITERIA_MAX) errors.criteria = `At most ${CRITERIA_MAX} criteria.`
  criteria.forEach((criterion, i) => {
    const key = (field: string) => `criteria.${i}.${field}`
    const name = criterion.name.trim()
    if (!name) errors[key('name')] = 'Enter a name.'
    else if (name.length > 200) errors[key('name')] = 'At most 200 characters.'
    const max = Number(criterion.max)
    if (!Number.isInteger(max) || max < 1 || max > 10) {
      errors[key('max')] = 'Enter a whole number from 1 to 10.'
      return
    }
    if (criterion.anchors.slice(0, max + 1).some((a) => !a.trim() || a.trim().length > 500))
      errors[key('anchors')] = `Describe every score from 0 to ${max} in at most 500 characters.`
  })
}

function toFields(values: RubricValues): RubricFields {
  const semantic = isSemantic(values.question_type)
  return {
    title: values.title.trim(),
    subject_id: values.subject_id,
    model_answer: semantic ? values.model_answer : null,
    concepts: semantic
      ? values.concepts.map((c) => ({
          id: c.id,
          description: c.description.trim(),
          aliases: parseList(c.aliases, /\n/),
          weight: Number(c.weight),
          resource_ids: parseList(c.resource_ids.toLowerCase()),
          caution_rules: c.rules.map((r) => ({ id: r.id, kind: r.kind, phrase: r.phrase.trim() })),
        }))
      : [],
    human_criteria: values.criteria.map((c) => ({
      id: c.id,
      name: c.name.trim(),
      max: Number(c.max),
      anchors: Object.fromEntries(
        c.anchors.slice(0, Number(c.max) + 1).map((text, score) => [String(score), text.trim()]),
      ),
    })),
    source_refs: parseList(values.source_refs.toLowerCase()),
  }
}

export function toNewRubric(values: RubricValues): RubricCreate {
  const { model_answer, ...fields } = toFields(values)
  return {
    question_type: values.question_type,
    ...fields,
    ...(model_answer ? { model_answer } : {}),
  }
}

/** API-49: only what changed. Returns null when nothing did. */
export function toRevision(values: RubricValues, detail: RubricDetail): RubricUpdate | null {
  const now = toFields(values)
  const before = toFields(initialRubric(detail))
  const changed = (Object.keys(now) as (keyof RubricFields)[]).filter(
    (name) => JSON.stringify(now[name]) !== JSON.stringify(before[name]),
  )
  if (changed.length === 0) return null
  const changes = Object.fromEntries(changed.map((name) => [name, now[name]]))
  return { expected_revision: detail.revision, ...changes }
}
