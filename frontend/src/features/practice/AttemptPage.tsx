import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams } from 'react-router'

import { getAttempt } from '@/api/attempts'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { useSubjects } from '@/features/materials/useMaterials'
import { Loading } from '@/features/progress/LoadStates'

import { AttemptOutcome } from './AttemptOutcome'
import { practiceErrorMessage } from './errors'
import { Quiz } from './Quiz'

const MODES: Record<string, string> = {
  TOPIC: 'Topic practice',
  QUESTION_BANK: 'Practice set',
  MOCK_PAPER: 'Practice paper',
}

/** Opens an attempt: the quiz while it is open, the checking/result view once it has closed. */
export function AttemptPage() {
  const { attemptId = '' } = useParams()
  const [finished, setFinished] = useState(false)
  const attempt = useQuery({
    queryKey: ['attempt', attemptId],
    queryFn: ({ signal }) => getAttempt(attemptId, signal),
    // The quiz keeps its own state: never swap its data from under it.
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  })
  const subjects = useSubjects()

  if (attempt.isPending)
    return (
      <AppShell>
        <Loading />
      </AppShell>
    )
  if (attempt.isError)
    return (
      <AppShell>
        <Alert tone="error">{practiceErrorMessage(attempt.error)}</Alert>
      </AppShell>
    )

  const data = attempt.data
  const subject = subjects.data?.find((s) => s.id === data.subject_id)?.name
  const title =
    data.paper?.title ??
    `${subject ?? 'Practice'} · ${data.time_limit_minutes ? 'Timed' : 'Untimed'} ${MODES[data.mode]?.toLowerCase() ?? 'practice'}`

  if (data.status !== 'IN_PROGRESS' || finished)
    return <AttemptOutcome attemptId={attemptId} title={title} paper={data.paper} />
  return <Quiz key={data.id} attempt={data} title={title} onFinished={() => setFinished(true)} />
}
