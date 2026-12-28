import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import * as authApi from '@/api/auth'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { TextField } from '@/components/ui/TextField'

import { authErrorMessage, fieldErrorsFrom } from './errors'
import { SubjectsEditor } from './SubjectsEditor'
import { useAuth } from './useAuth'
import { validateProfile, type FieldErrors } from './validation'

type Field = 'name' | 'examYear'

function ProfileForm({ user }: { user: authApi.Me }) {
  const { setUser } = useAuth()
  const [name, setName] = useState(user.name)
  const [examYear, setExamYear] = useState(String(user.preferences.target_exam_year ?? ''))
  const [subjects, setSubjects] = useState(user.preferences.optional_subjects)
  const [errors, setErrors] = useState<FieldErrors<Field>>({})
  const save = useMutation({
    mutationFn: authApi.updateMe,
    onSuccess: (saved) => {
      setUser(saved)
      setName(saved.name)
    },
    onError: (error) => setErrors({ name: fieldErrorsFrom(error).name }),
  })

  /** Any edit makes the last "saved" or error message stale. */
  function edited() {
    if (save.isSuccess || save.isError) save.reset()
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found = validateProfile({ name, examYear })
    setErrors(found)
    save.reset()
    if (Object.keys(found).length > 0) return
    save.mutate({
      name: name.trim(),
      preferences: {
        target_exam_year: examYear.trim() ? Number(examYear) : null,
        optional_subjects: subjects,
      },
    })
  }

  return (
    <form className="space-y-4" onSubmit={onSubmit} noValidate aria-label="Profile">
      <TextField
        label="Full name"
        autoComplete="name"
        value={name}
        onChange={(e) => {
          setName(e.target.value)
          edited()
        }}
        error={errors.name}
      />
      <TextField
        label="Target exam year"
        inputMode="numeric"
        value={examYear}
        onChange={(e) => {
          setExamYear(e.target.value)
          edited()
        }}
        error={errors.examYear}
        hint="Optional."
      />
      <SubjectsEditor
        subjects={subjects}
        onChange={(next) => {
          setSubjects(next)
          edited()
        }}
      />
      {save.isError && <Alert tone="error">{authErrorMessage(save.error)}</Alert>}
      {save.isSuccess && <Alert tone="success">Profile saved.</Alert>}
      <Button type="submit" disabled={save.isPending}>
        {save.isPending ? 'Saving…' : 'Save changes'}
      </Button>
    </form>
  )
}

/** The signed-in person's profile (API-04, API-05). RequireAuth handles loading GET /me. */
export function ProfilePage() {
  const { user } = useAuth()
  if (!user) return null

  return (
    <>
      <div>
        <h1>Your profile</h1>
        <p className="mt-1 text-sm text-muted">
          {user.email} · {user.role === 'ADMIN' ? 'Administrator' : 'Student'} · joined{' '}
          {new Date(user.created_at).toLocaleDateString('en-GB', { dateStyle: 'long' })}
        </p>
      </div>
      <ProfileForm user={user} />
      <section className="space-y-2 border-t border-line pt-6">
        <h2 className="text-2xl">Password</h2>
        <p className="text-sm text-muted">
          Changing your password signs you out on every other device.
        </p>
        <Link
          to="/account/password"
          className="text-sm font-medium text-action underline underline-offset-2"
        >
          Change password
        </Link>
      </section>
      <section className="space-y-2 border-t border-line pt-6">
        <h2 className="text-2xl">Delete account</h2>
        <p className="text-sm text-muted">Ask for your account and its data to be deleted.</p>
        <Link to="/account/delete" className="text-sm font-medium text-error underline">
          Delete my account
        </Link>
      </section>
    </>
  )
}
