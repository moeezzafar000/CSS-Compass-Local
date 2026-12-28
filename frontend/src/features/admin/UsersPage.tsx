import { useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { USER_STATUSES, listUsers, setUserStatus } from '@/api/admin'
import type { SafeUser } from '@/api/auth'
import { Alert } from '@/components/ui/Alert'
import { Badge, type BadgeTone } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { useAuth } from '@/features/auth/useAuth'

import { adminErrorMessage } from './errors'
import { choices, label } from './format'
import { LoadError } from './LoadError'
import { Pager } from './Pager'
import { useListParams } from './useListParams'

const TONES: Record<SafeUser['status'], BadgeTone> = {
  ACTIVE: 'success',
  INACTIVE: 'neutral',
  PENDING_DELETION: 'warning',
}

function UserRow({
  user,
  isSelf,
  busy,
  onChange,
}: {
  user: SafeUser
  isSelf: boolean
  busy: boolean
  onChange: (status: 'ACTIVE' | 'INACTIVE') => void
}) {
  const [confirming, setConfirming] = useState(false)
  const next = user.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE'
  const canChange = !isSelf && user.status !== 'PENDING_DELETION'

  return (
    <Card className="space-y-3 !p-4">
      <div>
        <h2 className="text-xl">{user.name}</h2>
        <p className="flex flex-wrap items-center gap-2 text-[13px] text-muted">
          <Badge tone={TONES[user.status]}>{label(user.status)}</Badge>
          <span>{user.email}</span>
          <span>{label(user.role)}</span>
          {user.reviewer_capability ? <span>Reviewer</span> : null}
          <span>Joined {user.created_at.slice(0, 10)}</span>
        </p>
      </div>
      {isSelf && <p className="text-[13px] text-muted">This is your account.</p>}
      {canChange && !confirming && (
        <Button
          variant="secondary"
          disabled={busy}
          aria-label={`${next === 'INACTIVE' ? 'Deactivate' : 'Activate'}: ${user.name}`}
          onClick={() => (next === 'INACTIVE' ? setConfirming(true) : onChange(next))}
        >
          {next === 'INACTIVE' ? 'Deactivate' : 'Activate'}
        </Button>
      )}
      {canChange && confirming && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-sm">
            {user.name} will be signed out and cannot sign in until activated again.
          </p>
          <Button
            disabled={busy}
            aria-label={`Confirm deactivate: ${user.name}`}
            onClick={() => {
              setConfirming(false)
              onChange('INACTIVE')
            }}
          >
            Confirm deactivate
          </Button>
          <Button variant="secondary" onClick={() => setConfirming(false)}>
            Cancel
          </Button>
        </div>
      )}
    </Card>
  )
}

export function UsersPage() {
  const { user: me } = useAuth()
  const { get, page, setFilter } = useListParams()
  const filters = { q: get('q'), role: get('role'), status: get('status'), page }
  const queryClient = useQueryClient()
  const list = useQuery({
    queryKey: ['admin', 'users', filters],
    queryFn: ({ signal }) => listUsers(filters, signal),
    placeholderData: keepPreviousData,
  })
  const change = useMutation({
    mutationFn: ({ id, status }: { id: string; status: 'ACTIVE' | 'INACTIVE' }) =>
      setUserStatus(id, status),
    // Reload also after a failure, so the list shows what is really stored.
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['admin', 'users'] }),
  })

  return (
    <>
      <PageHeader overline="Management" title="Users" />
      <label className="block text-sm font-medium">
        Search users
        <input
          type="search"
          className="mt-2 block w-full rounded-lg border border-line bg-surface px-3"
          maxLength={100}
          value={filters.q}
          onChange={(e) => setFilter('q', e.target.value)}
        />
      </label>
      <SelectField
        label="Role"
        value={filters.role}
        options={choices(['STUDENT', 'ADMIN'], 'All roles')}
        onChange={(e) => setFilter('role', e.target.value)}
      />
      <SelectField
        label="Status"
        value={filters.status}
        options={choices(USER_STATUSES, 'All statuses')}
        onChange={(e) => setFilter('status', e.target.value)}
      />
      {change.isError && <Alert tone="error">{adminErrorMessage(change.error)}</Alert>}
      {list.isPending && <p role="status">Loading…</p>}
      {list.isError && <LoadError error={list.error} onRetry={() => list.refetch()} />}
      {list.isPlaceholderData && (
        <div role="status" className="animate-pulse rounded-lg bg-sage p-5">
          Refreshing results…
        </div>
      )}
      {list.data && !list.isPlaceholderData && (
        <>
          {list.data.items.length === 0 && <p className="text-sm text-muted">No users.</p>}
          <div className="space-y-3">
            {list.data.items.map((item) => (
              <UserRow
                key={item.id}
                user={item}
                isSelf={item.id === me?.id}
                busy={change.isPending}
                onChange={(status) => change.mutate({ id: item.id, status })}
              />
            ))}
          </div>
          <Pager
            page={page}
            pageSize={list.data.page_size}
            total={list.data.total}
            onPage={(next) => setFilter('page', String(next))}
          />
        </>
      )}
    </>
  )
}
