import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import * as authApi from '@/api/auth'
import { ApiError } from '@/api/client'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { TextField } from '@/components/ui/TextField'

import { authErrorMessage } from './errors'
import { useAuth } from './useAuth'
import { PASSWORD_MAX, type FieldErrors } from './validation'

type Field = 'password' | 'confirm'

function deletionNotice(completeBy: string): string {
  const date = new Date(completeBy).toLocaleDateString('en-GB', { dateStyle: 'long' })
  return `Account deletion requested. You have been signed out, and deletion is due by ${date}.`
}

function deletionErrorMessage(error: unknown): string {
  // RECENT_LOGIN_REQUIRED covers both an old session and a wrong password; the server says which.
  if (error instanceof ApiError && error.code === 'RECENT_LOGIN_REQUIRED') return error.message
  if (error instanceof ApiError && error.code === 'CONFLICT')
    return 'Deletion has already been requested for this account.'
  return authErrorMessage(error)
}

/** API-06 DELETE /me: password again, type DELETE, and a sign-in from the last 15 minutes. */
export function DeleteAccountPage() {
  const { endSession, logout } = useAuth()
  const navigate = useNavigate()
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [errors, setErrors] = useState<FieldErrors<Field>>({})
  const [leaving, setLeaving] = useState(false)
  const remove = useMutation({
    mutationFn: authApi.deleteAccount,
    onSuccess: async (result) => {
      await endSession(deletionNotice(result.complete_by))
      navigate('/login', { replace: true })
    },
    onError: () => setPassword(''),
  })
  const needsSignIn =
    remove.error instanceof ApiError && remove.error.code === 'RECENT_LOGIN_REQUIRED'

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found: FieldErrors<Field> = {}
    if (!password) found.password = 'Enter your password.'
    else if (password.length > PASSWORD_MAX)
      found.password = `Password must be at most ${PASSWORD_MAX} characters.`
    if (confirm !== 'DELETE') found.confirm = 'Type DELETE in capital letters.'
    setErrors(found)
    remove.reset()
    if (Object.keys(found).length === 0) remove.mutate(password)
  }

  async function signInAgain() {
    setLeaving(true)
    try {
      await logout()
    } catch {
      // logout() already cleared the local session.
    }
    navigate('/login', { replace: true, state: { from: '/account/delete' } })
  }

  return (
    <>
      <h1>Delete your account</h1>
      <div className="space-y-2 text-sm text-muted">
        <p>
          You will be signed out everywhere straight away and will not be able to sign in again.
          Your consents are withdrawn. Within 7 days we permanently delete your account and its
          private data: your profile, sign-in sessions, answers, attempts, marks and feedback,
          bookmarks, reading history and consent records.
        </p>
        <p>
          Backup copies are kept for up to 30 days and then expire. If a backup is ever restored,
          your deletion is applied again before the app is used.
        </p>
        <p>
          You cannot cancel this in the app. For your security, you must have signed in during the
          last 15 minutes.
        </p>
      </div>
      <form className="space-y-4" onSubmit={onSubmit} noValidate aria-label="Delete account">
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password}
        />
        <TextField
          label="Type DELETE to confirm"
          autoComplete="off"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          error={errors.confirm}
        />
        {remove.isError && <Alert tone="error">{deletionErrorMessage(remove.error)}</Alert>}
        {needsSignIn && (
          <Button type="button" variant="secondary" onClick={signInAgain} disabled={leaving}>
            Sign in again
          </Button>
        )}
        <div className="flex items-center gap-4">
          <Button type="submit" variant="danger" disabled={remove.isPending}>
            {remove.isPending ? 'Requesting deletion…' : 'Delete my account'}
          </Button>
          <Link
            to="/account"
            className="text-sm font-medium text-action underline underline-offset-2"
          >
            Cancel
          </Link>
        </div>
      </form>
    </>
  )
}
