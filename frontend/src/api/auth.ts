import { apiGet, apiRequest, setCsrfToken } from './client'

export type Role = 'STUDENT' | 'ADMIN'
export type UserStatus = 'ACTIVE' | 'INACTIVE' | 'PENDING_DELETION'

/** SafeUser from backend/app/schemas/user.py. */
export interface SafeUser {
  id: string
  email: string
  name: string
  role: Role
  status: UserStatus
  reviewer_capability: boolean
  created_at: string
}

export interface Preferences {
  target_exam_year: number | null
  optional_subjects: string[]
}

/** API-04 GET /me. */
export interface Me extends SafeUser {
  preferences: Preferences
}

export interface RegisterInput {
  email: string
  password: string
  name: string
}

export interface LoginInput {
  email: string
  password: string
}

/** API-02 response. */
export interface LoginResponse {
  user: SafeUser
  csrf_token: string
  expires_at: string
}

/** API-01 POST /auth/register: creates a STUDENT account (no session). */
export function register(input: RegisterInput): Promise<SafeUser> {
  return apiRequest<SafeUser>('POST', '/auth/register', { body: input })
}

/** API-02 POST /auth/login: sets the session cookie and keeps the CSRF token in memory. */
export async function login(input: LoginInput): Promise<LoginResponse> {
  const result = await apiRequest<LoginResponse>('POST', '/auth/login', { body: input })
  setCsrfToken(result.csrf_token)
  return result
}

/** API-03 POST /auth/logout: revokes the session. The local token is cleared either way. */
export async function logout(): Promise<void> {
  try {
    await apiRequest<void>('POST', '/auth/logout')
  } finally {
    setCsrfToken(null)
  }
}

/** API-04 GET /me. */
export function getMe(signal?: AbortSignal): Promise<Me> {
  return apiGet<Me>('/me', { signal })
}

/** API-05 PATCH /me. A supplied `preferences` object replaces the stored one. */
export interface MeUpdate {
  name?: string
  preferences?: Preferences
}

export function updateMe(input: MeUpdate): Promise<Me> {
  return apiRequest<Me>('PATCH', '/me', { body: input })
}

/** API-06 202 response. */
export interface DeletionRequest {
  deletion_request_id: string
  state: 'REQUESTED' | 'DONE'
  complete_by: string
}

/** API-06 DELETE /me: needs a recent sign-in. On success every session is revoked. */
export function deleteAccount(password: string): Promise<DeletionRequest> {
  return apiRequest<DeletionRequest>('DELETE', '/me', { body: { password, confirm: 'DELETE' } })
}

/** API-55 request. */
export interface ChangePasswordInput {
  current_password: string
  new_password: string
}

/**
 * API-55 POST /me/password: every session is revoked and a fresh one starts, so the
 * response carries a new CSRF token (the cookie is replaced by the server).
 */
export async function changePassword(input: ChangePasswordInput): Promise<LoginResponse> {
  const result = await apiRequest<LoginResponse>('POST', '/me/password', { body: input })
  setCsrfToken(result.csrf_token)
  return result
}
