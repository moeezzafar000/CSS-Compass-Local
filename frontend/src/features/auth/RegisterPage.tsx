import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'

import { ApiError } from '@/api/client'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { TextField } from '@/components/ui/TextField'

import { AuthLayout } from './AuthLayout'
import { SignInAfterRegisterError } from './authContext'
import { authErrorMessage, fieldErrorsFrom } from './errors'
import { useAuth } from './useAuth'
import { PASSWORD_MIN, validateRegister, type FieldErrors } from './validation'

type Field = 'name' | 'email' | 'password' | 'confirmPassword'

export function RegisterPage() {
  const { register, status } = useAuth()
  const navigate = useNavigate()
  const [values, setValues] = useState<Record<Field, string>>({
    name: '',
    email: '',
    password: '',
    confirmPassword: '',
  })
  const [errors, setErrors] = useState<FieldErrors<Field>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (status === 'authenticated' && !submitting) return <Navigate to="/" replace />

  const set = (field: Field) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [field]: event.target.value }))

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found = validateRegister(values)
    setErrors(found)
    setFormError(null)
    if (Object.keys(found).length > 0) return
    setSubmitting(true)
    const input = {
      name: values.name.trim(),
      email: values.email.trim(),
      password: values.password,
    }
    try {
      await register(input)
      navigate('/', { replace: true })
    } catch (error) {
      setSubmitting(false)
      // The account exists but the follow-up sign-in failed: send the person to log in.
      if (error instanceof SignInAfterRegisterError) {
        navigate('/login', { replace: true, state: { notice: 'Account created. Please sign in.' } })
        return
      }
      const taken = error instanceof ApiError && error.code === 'EMAIL_TAKEN'
      setErrors(taken ? { email: 'This email is already registered.' } : fieldErrorsFrom(error))
      setFormError(authErrorMessage(error))
    }
  }

  return (
    <AuthLayout title="Create your account">
      {formError && <Alert tone="error">{formError}</Alert>}
      <form className="space-y-4" onSubmit={onSubmit} noValidate>
        <TextField
          label="Full name"
          autoComplete="name"
          value={values.name}
          onChange={set('name')}
          error={errors.name}
        />
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          value={values.email}
          onChange={set('email')}
          error={errors.email}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="new-password"
          value={values.password}
          onChange={set('password')}
          error={errors.password}
          hint={`At least ${PASSWORD_MIN} characters.`}
        />
        <TextField
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          value={values.confirmPassword}
          onChange={set('confirmPassword')}
          error={errors.confirmPassword}
        />
        <Button type="submit" className="w-full" disabled={submitting}>
          {submitting ? 'Creating account…' : 'Create account'}
        </Button>
      </form>
      <p className="text-center text-sm text-muted">
        Already have an account?{' '}
        <Link to="/login" className="font-medium text-action underline underline-offset-2">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
