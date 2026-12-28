import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import * as authApi from '@/api/auth'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { TextField } from '@/components/ui/TextField'

import { authErrorMessage, fieldErrorsFrom } from './errors'
import { validateChangePassword, type FieldErrors } from './validation'

type Field = 'currentPassword' | 'newPassword' | 'confirmPassword'

const SERVER_FIELDS: Record<string, Field> = {
  current_password: 'currentPassword',
  new_password: 'newPassword',
}

/** API-55 POST /me/password. Other sessions are signed out; this one continues. */
export function ChangePasswordPage() {
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [errors, setErrors] = useState<FieldErrors<Field>>({})
  const change = useMutation({
    mutationFn: authApi.changePassword,
    onSuccess: () => {
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
    },
    onError: (error) => {
      setCurrentPassword('')
      const found: FieldErrors<Field> = {}
      for (const [key, message] of Object.entries(fieldErrorsFrom(error))) {
        const field = SERVER_FIELDS[key]
        if (field) found[field] = message
      }
      setErrors(found)
    },
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found = validateChangePassword({ currentPassword, newPassword, confirmPassword })
    setErrors(found)
    change.reset()
    if (Object.keys(found).length === 0)
      change.mutate({ current_password: currentPassword, new_password: newPassword })
  }

  return (
    <>
      <h1>Change password</h1>
      <p className="text-sm text-muted">
        Use at least 12 characters. You will stay signed in here, and every other device will be
        signed out.
      </p>
      <form className="space-y-4" onSubmit={onSubmit} noValidate aria-label="Change password">
        <TextField
          label="Current password"
          type="password"
          autoComplete="current-password"
          value={currentPassword}
          onChange={(e) => setCurrentPassword(e.target.value)}
          error={errors.currentPassword}
        />
        <TextField
          label="New password"
          type="password"
          autoComplete="new-password"
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          error={errors.newPassword}
        />
        <TextField
          label="Confirm new password"
          type="password"
          autoComplete="new-password"
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          error={errors.confirmPassword}
        />
        {change.isError && <Alert tone="error">{authErrorMessage(change.error)}</Alert>}
        {change.isSuccess && (
          <Alert tone="success">Password changed. Other devices have been signed out.</Alert>
        )}
        <div className="flex items-center gap-4">
          <Button type="submit" disabled={change.isPending}>
            {change.isPending ? 'Saving…' : 'Change password'}
          </Button>
          <Link
            to="/account"
            className="text-sm font-medium text-action underline underline-offset-2"
          >
            Back to profile
          </Link>
        </div>
      </form>
    </>
  )
}
