import { createContext } from 'react'

import type { LoginInput, Me, RegisterInput } from '@/api/auth'

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous' | 'inactive' | 'error'

export interface AuthContextValue {
  status: AuthStatus
  user: Me | null
  /** Why the person was signed out, for the login page. */
  notice: string | null
  login: (input: LoginInput) => Promise<void>
  /** Creates the account, then signs in with the same credentials. */
  register: (input: RegisterInput) => Promise<void>
  logout: () => Promise<void>
  /** Store the profile the server returned after a change. */
  setUser: (user: Me) => void
  /** Sign out locally when the server has already revoked the session. */
  endSession: (notice: string) => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | null>(null)

/** register() created the account but the sign-in that follows failed (for example, 429). */
export class SignInAfterRegisterError extends Error {
  readonly cause: unknown

  constructor(cause: unknown) {
    super('Account created, but signing in failed.')
    this.name = 'SignInAfterRegisterError'
    this.cause = cause
  }
}
