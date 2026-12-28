import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { getLecture, getLectureRelated, getLectures, type LectureFilters } from '@/api/lectures'

export const PAGE_SIZE = 12
/** The most the API returns in one page. Enough to build the subject tabs. */
const ALL = 50

export interface SubjectTab {
  id: string
  name: string
}

export function useLectureList(filters: LectureFilters) {
  return useQuery({
    queryKey: ['lectures', 'list', filters],
    queryFn: ({ signal }) => getLectures({ ...filters, page_size: PAGE_SIZE }, signal),
    placeholderData: keepPreviousData,
  })
}

/** Subjects that have at least one published lecture, by name. */
export function useSubjectTabs() {
  return useQuery({
    queryKey: ['lectures', 'subjects'],
    queryFn: ({ signal }) => getLectures({ page_size: ALL }, signal),
    select: (page): SubjectTab[] => {
      const seen = new Map<string, string>()
      for (const lecture of page.items) {
        if (!seen.has(lecture.subject_id))
          seen.set(lecture.subject_id, lecture.subject_name ?? 'Subject')
      }
      return [...seen]
        .map(([id, name]) => ({ id, name }))
        .sort((a, b) => a.name.localeCompare(b.name))
    },
  })
}

export function useLecture(id: string) {
  return useQuery({
    queryKey: ['lectures', 'one', id],
    queryFn: ({ signal }) => getLecture(id, signal),
  })
}

export function useLectureRelated(id: string) {
  return useQuery({
    queryKey: ['lectures', 'related', id],
    queryFn: ({ signal }) => getLectureRelated(id, signal),
  })
}
