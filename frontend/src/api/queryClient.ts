import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'

import { ApiError, setCsrfToken } from './client'

export const ME_QUERY_KEY = ['me'] as const
/** A one-off message for the login page, for example why the person was signed out. */
export const SIGN_IN_NOTICE_KEY = ['sign-in-notice'] as const

export const SESSION_ENDED_NOTICE = 'Your session ended. Please sign in again.'

/** 401 codes meaning the session is gone. Login's own 401 is INVALID_CREDENTIALS. */
const SESSION_LOST_CODES = new Set(['UNAUTHENTICATED', 'SESSION_EXPIRED'])

/**
 * Forget the signed-in user and everything cached for them, so protected routes send the
 * person to /login, which shows `notice`.
 */
export function endSession(client: QueryClient, notice: string | null): void {
  setCsrfToken(null)
  client.setQueryData(SIGN_IN_NOTICE_KEY, notice)
  // Keep these two queries so their observers do not refetch straight away.
  const keep: readonly unknown[] = [ME_QUERY_KEY[0], SIGN_IN_NOTICE_KEY[0]]
  client.removeQueries({ predicate: (query) => !keep.includes(query.queryKey[0]) })
  client.setQueryData(ME_QUERY_KEY, null)
}

/**
 * One QueryClient for the app. A query or mutation that finds the session expired or revoked
 * ends it locally; one that finds the account no longer active re-checks GET /me, so the
 * route guard can say so.
 */
export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error, query) => handleSessionLost(error, query.queryKey[0] === ME_QUERY_KEY[0]),
    }),
    mutationCache: new MutationCache({ onError: (error) => handleSessionLost(error) }),
    defaultOptions: {
      queries: {
        retry: (failureCount, error) =>
          !(error instanceof ApiError && error.status < 500) && failureCount < 2,
        refetchOnWindowFocus: false,
      },
    },
  })

  function handleSessionLost(error: unknown, fromMeQuery = false): void {
    if (!(error instanceof ApiError)) return
    if (error.status === 401 && SESSION_LOST_CODES.has(error.code)) {
      // Only tell someone their session ended if they were signed in.
      const wasSignedIn = Boolean(client.getQueryData(ME_QUERY_KEY))
      if (wasSignedIn) endSession(client, SESSION_ENDED_NOTICE)
    } else if (error.status === 403 && error.code === 'ACCOUNT_INACTIVE' && !fromMeQuery) {
      // Not for GET /me itself: re-checking it from its own failure would never stop.
      void client.invalidateQueries({ queryKey: ME_QUERY_KEY })
    }
  }

  return client
}
