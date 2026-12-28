import { useMutation, useQueryClient } from '@tanstack/react-query'

import { reviewContent, withdrawMaterial, type ContentType, type ReviewDecision } from '@/api/admin'

export interface Decision {
  id: string
  revision: number
  decision: ReviewDecision
  reason?: string
}

/** Review a material or question, then reload the admin data (also after a failure). */
export function useReview(type: ContentType) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, revision, decision, reason }: Decision) => {
      // Materials are withdrawn through API-43; everything else goes through API-32.
      if (type === 'resource' && decision === 'WITHDRAW') {
        await withdrawMaterial(id, { expected_revision: revision, reason: reason! })
      } else {
        await reviewContent(type, id, { decision, expected_revision: revision, reason })
      }
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['admin'] }),
  })
}
