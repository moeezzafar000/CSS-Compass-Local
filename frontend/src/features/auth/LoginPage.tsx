import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'

import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { TextField } from '@/components/ui/TextField'

import { AuthLayout } from './AuthLayout'
import { authErrorMessage, fieldErrorsFrom } from './errors'
import { useAuth } from './useAuth'
import { validateLogin, type FieldErrors } from './validation'

interface LocationState {
  from?: string
  notice?: string
}

export function LoginPage() {
  const { login, status, notice: sessionNotice } = useAuth()
  const navigate = useNavigate()
  const state = (useLocation().state ?? {}) as LocationState
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<FieldErrors<'email' | 'password'>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated' && !submitting) return <Navigate to={state.from ?? '/'} replace />

  const notice = sessionNotice ?? state.notice

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found = validateLogin({ email, password })
    setErrors(found)
    setFormError(null)
    if (Object.keys(found).length > 0) return
    setSubmitting(true)
    try {
      await login({ email: email.trim(), password })
      navigate(state.from ?? '/', { replace: true })
    } catch (error) {
      setErrors(fieldErrorsFrom(error))
      setFormError(authErrorMessage(error))
      setPassword('')
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout title="Sign in">
      {notice && !formError && <Alert tone="info">{notice}</Alert>}
      {formError && <Alert tone="error">{formError}</Alert>}
      <form className="space-y-4" onSubmit={onSubmit} noValidate>
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={errors.email}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password}
        />
        <Button type="submit" className="w-full" disabled={submitting}>
          {submitting ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
      <p className="text-center text-sm text-muted">
        New here?{' '}
        <Link to="/register" className="font-medium text-action underline underline-offset-2">
          Create an account
        </Link>
      </p>
    </AuthLayout>
  )
}
