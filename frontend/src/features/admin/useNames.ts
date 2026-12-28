/** Lists that show names, so admins never type or read a database id (D38). */
import { useQuery } from '@tanstack/react-query'

import { listRubrics, listSources, type RubricSummary } from '@/api/admin'
import { getSubjects, getTopics, searchMaterials, type ResourceCard } from '@/api/materials'
import type { Choice } from '@/components/ui/CheckList'

import { label } from './format'

export interface Names {
  choices: Choice[]
  /** False until the list has arrived: an unmatched value is not yet "unknown". */
  ready: boolean
  error: unknown
  retry: () => void
}

interface Query<T> {
  data: T | undefined
  error: unknown
  refetch: () => unknown
}

/** `waiting`: nothing to load yet (no subject chosen), which is an empty list, not a loading one. */
function names<T>(query: Query<T[]>, choice: (item: T) => Choice, waiting = false): Names {
  return {
    choices: query.data?.map(choice) ?? [],
    ready: waiting || query.data !== undefined,
    error: query.error,
    retry: () => void query.refetch(),
  }
}

/** The name for a stored value, or `unknown` once the list is in and does not have it. */
export function nameOf(list: Names, value: string, unknown: string): string {
  const found = list.choices.find((c) => c.value === value)
  return found?.label ?? (list.ready ? unknown : 'Loading…')
}

export function useSubjectNames(): Names {
  const query = useQuery({ queryKey: ['subjects'], queryFn: ({ signal }) => getSubjects(signal) })
  return names(query, (s) => ({ value: s.id, label: s.name }))
}

/** The topics of one subject; nothing is loaded until a subject is chosen. */
export function useTopicNames(subjectId: string): Names {
  const query = useQuery({
    queryKey: ['topics', subjectId],
    queryFn: ({ signal }) => getTopics(subjectId, signal),
    enabled: subjectId !== '',
  })
  return names(query, (t) => ({ value: t.id, label: t.name }), subjectId === '')
}

/** Every topic, named with its subject, for screens that do not ask for a subject first. */
export function useAllTopicNames(): Names {
  const subjects = useSubjectNames()
  const topics = useQuery({
    queryKey: ['topics', ''],
    queryFn: ({ signal }) => getTopics('', signal),
  })
  const subjectOf = new Map(subjects.choices.map((c) => [c.value, c.label]))
  const list = names(topics, (t) => ({
    value: t.id,
    label: `${subjectOf.get(t.subject_id) ?? 'Subject'} · ${t.name}`,
  }))
  list.choices.sort((a, b) => a.label.localeCompare(b.label))
  return {
    choices: list.choices,
    ready: list.ready && subjects.ready,
    error: list.error ?? subjects.error,
    retry: () => {
      list.retry()
      subjects.retry()
    },
  }
}

export function useSourceNames(): Names {
  const query = useQuery({
    queryKey: ['admin', 'sources'],
    queryFn: ({ signal }) => listSources(signal),
  })
  return names(query, (s) => ({ value: s.id, label: `${s.title} (${s.publisher})` }))
}

/** Collects every page, so a picker never silently misses an item. */
async function everyPage<T>(load: (page: number) => Promise<{ items: T[]; total: number }>) {
  const items: T[] = []
  for (let page = 1; ; page += 1) {
    const body = await load(page)
    items.push(...body.items)
    if (body.items.length === 0 || items.length >= body.total) return items
  }
}

export function rubricName(rubric: {
  title: string
  version: number
  status: RubricSummary['status']
}) {
  return `${rubric.title}, version ${rubric.version} (${label(rubric.status)})`
}

/** The rubric versions a question of this subject and type can use. */
export function useRubricNames(subjectId: string, type: string): Names {
  const query = useQuery({
    queryKey: ['admin', 'rubrics', 'all', subjectId, type],
    queryFn: ({ signal }) =>
      everyPage<RubricSummary>((page) =>
        listRubrics({ subject_id: subjectId, type, page }, signal),
      ),
    enabled: subjectId !== '',
  })
  return names(query, (r) => ({ value: r.id, label: rubricName(r) }), subjectId === '')
}

/** A subject's published study material, for linking from a rubric concept. */
export function useResourceNames(subjectId: string): Names {
  const query = useQuery({
    queryKey: ['materials', 'all', subjectId],
    queryFn: ({ signal }) =>
      everyPage<ResourceCard>((page) =>
        searchMaterials({ subject_id: subjectId, page, page_size: 50 }, signal),
      ),
    enabled: subjectId !== '',
  })
  return names(
    query,
    (r) => ({ value: r.id, label: `${r.title} (${label(r.type)})` }),
    subjectId === '',
  )
}
