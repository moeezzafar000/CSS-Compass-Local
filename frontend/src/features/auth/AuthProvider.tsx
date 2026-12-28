import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, type ReactNode } from 'react'

import * as authApi from '@/api/auth'
import { ApiError } from '@/api/client'
import { endSession, ME_QUERY_KEY, SIGN_IN_NOTICE_KEY } from '@/api/queryClient'

import {
  AuthContext,
  SignInAfterRegisterError,
  type AuthContextValue,
  type AuthStatus,
} from './authContext'

/** GET /me, with "no session" (401) as a normal null result rather than an error. */
async function fetchMe({ signal }: { signal: AbortSignal }): Promise<authApi.Me | null> {
  try {
    return await authApi.getMe(signal)
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

/**
 * TanStack Query tells components about cache changes on a 0 ms timer. Waiting for one means
 * the route guards have the new auth state before a caller navigates; without it the app
 * bounces between the old and new page.
 */
function rendered(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 0))
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const me = useQuery({ queryKey: ME_QUERY_KEY, queryFn: fetchMe, staleTime: 60_000 })

  // Never fetched: written by endSession() and read by the login page.
  const notice = useQuery<string | null>({
    queryKey: SIGN_IN_NOTICE_KEY,
    queryFn: () => null,
    enabled: false,
    gcTime: Infinity,
  })

  const login = useCallback(
    async (input: authApi.LoginInput) => {
      await authApi.login(input)
      // Load the full profile (with preferences) before the app treats us as signed in.
      await queryClient.fetchQuery({ queryKey: ME_QUERY_KEY, queryFn: fetchMe })
      queryClient.setQueryData(SIGN_IN_NOTICE_KEY, null)
      await rendered()
    },
    [queryClient],
  )

  const register = useCallback(
    async (input: authApi.RegisterInput) => {
      await authApi.register(input)
      try {
        await login({ email: input.email, password: input.password })
      } catch (error) {
        throw new SignInAfterRegisterError(error)
      }
    },
    [login],
  )

  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } finally {
      // Sign out locally even if the server call failed (for example, the network
      // is down); the server session then ends at its idle or absolute expiry.
      endSession(queryClient, null)
      await rendered()
    }
  }, [queryClient])

  const setUser = useCallback(
    (user: authApi.Me) => queryClient.setQueryData(ME_QUERY_KEY, user),
    [queryClient],
  )

  const end = useCallback(
    (message: string) => {
      endSession(queryClient, message)
      return rendered()
    },
    [queryClient],
  )

  const status: AuthStatus = useMemo(() => {
    if (me.isPending) return 'loading'
    if (me.isError) {
      const error = me.error
      return error instanceof ApiError && error.code === 'ACCOUNT_INACTIVE' ? 'inactive' : 'error'
    }
    return me.data ? 'authenticated' : 'anonymous'
  }, [me.isPending, me.isError, me.error, me.data])

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user: me.data ?? null,
      notice: notice.data ?? null,
      login,
      register,
      logout,
      setUser,
      endSession: end,
    }),
    [status, me.data, notice.data, login, register, logout, setUser, end],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
