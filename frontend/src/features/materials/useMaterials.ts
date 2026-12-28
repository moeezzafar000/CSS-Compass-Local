import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  addBookmark,
  getBookmarks,
  getMaterial,
  getSubjects,
  getTopics,
  removeBookmark,
  searchMaterials,
  type MaterialFilters,
} from '@/api/materials'

export const PAGE_SIZE = 20

export function useSubjects() {
  return useQuery({ queryKey: ['subjects'], queryFn: ({ signal }) => getSubjects(signal) })
}

export function useTopics(subjectId: string) {
  return useQuery({
    queryKey: ['topics', subjectId],
    queryFn: ({ signal }) => getTopics(subjectId, signal),
  })
}

export function useMaterialList(filters: MaterialFilters, enabled = true) {
  return useQuery({
    queryKey: ['materials', 'list', filters],
    queryFn: ({ signal }) => searchMaterials({ ...filters, page_size: PAGE_SIZE }, signal),
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useMaterial(id: string) {
  return useQuery({
    queryKey: ['materials', 'one', id],
    queryFn: ({ signal }) => getMaterial(id, signal),
  })
}

export function useBookmarkList(page: number, pageSize = 50) {
  return useQuery({
    queryKey: ['bookmarks', page, pageSize],
    queryFn: ({ signal }) => getBookmarks(page, pageSize, signal),
    placeholderData: keepPreviousData,
  })
}

/** Save or unsave one resource, then refresh every list that shows the saved state. */
export function useToggleBookmark() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, saved }: { id: string; saved: boolean }) => {
      if (saved) await removeBookmark(id)
      else await addBookmark(id)
    },
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['materials'] }),
        client.invalidateQueries({ queryKey: ['bookmarks'] }),
      ]),
  })
}
