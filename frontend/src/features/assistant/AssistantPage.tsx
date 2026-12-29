import { useSearchParams } from 'react-router'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import {
  askForGuidance,
  getAssistantReadings,
  MAX_DRAFT_WORDS,
  MAX_QUERY_CHARS,
  type Citation,
  type GuidanceMode,
} from '@/api/assistant'
import { getSubjects, getTopics } from '@/api/materials'
import { AppShell } from '@/components/layout/AppShell'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { TextAreaField } from '@/components/ui/TextAreaField'

import { assistantErrorMessage } from './errors'
import { GuidanceResult } from './GuidanceResult'

const MODES: { id: GuidanceMode; label: string; hint: string }[] = [
  {
    id: 'EXPLAIN',
    label: 'Explain',
    hint: 'Passages from approved material that match your question.',
  },
  { id: 'OUTLINE', label: 'Outline', hint: 'A reviewed outline with points from those passages.' },
  {
    id: 'IMPROVE',
    label: 'Improve my draft',
    hint: 'Layout suggestions and points your draft may have missed. Your draft is not saved.',
  },
]

function wordCount(text: string): number {
  const trimmed = text.trim()
  return trimmed ? trimmed.split(/\s+/).length : 0
}

/** SCR-06 assistant half (UC-08, API-25): retrieved guidance only, nothing generated. */
export function AssistantPage() {
  const [params] = useSearchParams()
  const [subjectId, setSubjectId] = useState(params.get('subject') ?? '')
  const [topicId, setTopicId] = useState(params.get('topic') ?? '')
  const [mode, setMode] = useState<GuidanceMode>(
    params.get('mode') === 'IMPROVE'
      ? 'IMPROVE'
      : params.get('mode') === 'OUTLINE'
        ? 'OUTLINE'
        : 'EXPLAIN',
  )
  const [query, setQuery] = useState('')
  const [context, setContext] = useState<Citation | null>(null)
  const [draft, setDraft] = useState('')

  const subjects = useQuery({
    queryKey: ['subjects'],
    queryFn: ({ signal }) => getSubjects(signal),
  })
  const topics = useQuery({
    queryKey: ['topics', subjectId],
    queryFn: ({ signal }) => getTopics(subjectId, signal),
    enabled: Boolean(subjectId),
  })
  const readings = useQuery({
    queryKey: ['assistant-readings', topicId],
    queryFn: ({ signal }) => getAssistantReadings(topicId, signal),
    enabled: Boolean(topics.data?.some((topic) => topic.id === topicId)),
    retry: false,
  })
  const ask = useMutation({ mutationFn: askForGuidance, gcTime: 0 })

  const words = wordCount(draft)
  const question = query.trim()
  const queryTooLong = question.length > MAX_QUERY_CHARS
  const draftTooLong = words > MAX_DRAFT_WORDS || draft.length > 8000
  const needsDraft = mode === 'IMPROVE'
  const canAsk =
    Boolean(topics.data?.some((t) => t.id === topicId)) &&
    query.trim().length > 0 &&
    !queryTooLong &&
    (!needsDraft || (words > 0 && !draftTooLong)) &&
    !ask.isPending

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (!canAsk) return
    ask.mutate({
      topic_id: topicId,
      query: question,
      ...(context ? { context_resource_id: context.resource_id } : {}),
      mode,
      ...(needsDraft ? { draft_text: draft } : {}),
    })
  }

  const subjectOptions = [
    { value: '', label: 'Choose a subject' },
    ...(subjects.data ?? []).map((s) => ({ value: s.id, label: s.name })),
  ]
  const topicOptions = [
    { value: '', label: subjectId ? 'Choose a topic' : 'Choose a subject first' },
    ...(topics.data ?? []).map((t) => ({ value: t.id, label: t.name })),
  ]

  return (
    <AppShell>
      <PageHeader
        overline="Study"
        title="Learning assistant"
        description="Ask about a topic and get passages from approved study material, with their sources. It does not write answers for you."
      />
      <Card>
        <form className="space-y-5" onSubmit={onSubmit} noValidate>
          {subjects.isError && <Alert tone="error">{assistantErrorMessage(subjects.error)}</Alert>}
          <div className="grid gap-4 md:grid-cols-2">
            <SelectField
              label="Subject"
              value={subjectId}
              options={subjectOptions}
              onChange={(e) => {
                ask.reset()
                setContext(null)
                setSubjectId(e.target.value)
                setTopicId('')
              }}
            />
            <SelectField
              label="Topic"
              value={topicId}
              options={topicOptions}
              disabled={!subjectId || topics.isPending}
              onChange={(e) => {
                ask.reset()
                setContext(null)
                setTopicId(e.target.value)
              }}
            />
          </div>
          {topics.isError && (
            <Alert tone="error">
              {assistantErrorMessage(topics.error)}{' '}
              <Button type="button" variant="ghost" onClick={() => void topics.refetch()}>
                Retry topics
              </Button>
            </Alert>
          )}
          <fieldset className="space-y-2">
            <legend className="text-[15px] font-medium text-ink">What do you need?</legend>
            <div className="grid gap-2 md:grid-cols-3">
              {MODES.map((m) => (
                <label
                  key={m.id}
                  className={`cursor-pointer rounded-md border p-3 text-[15px] ${mode === m.id ? 'border-action bg-sage' : 'border-edge'}`}
                >
                  <input
                    type="radio"
                    name="mode"
                    value={m.id}
                    checked={mode === m.id}
                    onChange={() => {
                      ask.reset()
                      setMode(m.id)
                    }}
                    className="mr-2"
                  />
                  <span className="font-medium text-heading">{m.label}</span>
                  <span className="mt-1 block text-[13px] text-muted">{m.hint}</span>
                </label>
              ))}
            </div>
          </fieldset>
          {!context && readings.data && (
            readings.data.length ? (
              <details key={topicId} className="rounded-lg border border-line p-3 text-sm">
                <summary className="cursor-pointer font-medium text-action">
                  Searchable readings ({readings.data.length})
                </summary>
                <p className="mt-2 text-muted">Choose a title to use as your question.</p>
                <ul className="mt-2 space-y-2">
                  {readings.data.map((item) => (
                    <li key={item.resource_id}>
                      <button
                        type="button"
                        className="text-left text-action underline underline-offset-2"
                        onClick={() => {
                          ask.reset()
                          setQuery(item.title)
                          document.getElementById('assistant-question')?.focus()
                        }}
                      >
                        {item.title}
                      </button>
                    </li>
                  ))}
                </ul>
              </details>
            ) : (
              <Alert tone="warning">
                No searchable passages are available for this topic yet. You can still look up a
                library article by its title or choose another topic.
              </Alert>
            )
          )}
          {context && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-sage p-3 text-sm">
              <span>
                Searching only <strong>{context.title}</strong>
              </span>
              <Button
                variant="ghost"
                type="button"
                onClick={() => {
                  setContext(null)
                  ask.reset()
                }}
              >
                Clear context
              </Button>
            </div>
          )}
          <TextAreaField
            id="assistant-question"
            label="Your question"
            rows={3}
            value={query}
            onChange={(e) => {
              ask.reset()
              setQuery(e.target.value)
            }}
            placeholder={
              context
                ? 'Ask a follow-up about this reading.'
                : readings.data?.[0]?.title ?? 'Ask a specific question or enter a library title.'
            }
            error={queryTooLong ? `Keep it to ${MAX_QUERY_CHARS} characters.` : undefined}
            hint={`${question.length} of ${MAX_QUERY_CHARS} characters`}
          />
          {needsDraft && (
            <TextAreaField
              label="Your draft"
              rows={8}
              value={draft}
              onChange={(e) => {
                ask.reset()
                setDraft(e.target.value)
              }}
              error={
                draft.length > 8000
                  ? 'Keep it to 8000 characters.'
                  : draftTooLong
                    ? `Keep it to ${MAX_DRAFT_WORDS} words.`
                    : undefined
              }
              hint={`${words} of ${MAX_DRAFT_WORDS} words. It is checked, never saved or changed.`}
            />
          )}
          <p className="text-sm text-muted">
            Up to 20 questions per hour. Drafts stay out of your practice history.
          </p>
          <Button type="submit" disabled={!canAsk}>
            {ask.isPending ? 'Searching…' : 'Ask'}
          </Button>
        </form>
      </Card>
      {ask.isPending && <p role="status">Looking for evidence in this topic…</p>}
      {ask.isError && (
        <Alert tone="error">
          {assistantErrorMessage(ask.error)}{' '}
          <Button type="button" variant="ghost" onClick={() => ask.reset()}>
            Dismiss
          </Button>
        </Alert>
      )}
      {ask.data && !ask.isPending && (
        <GuidanceResult
          guidance={ask.data}
          followUp={(source) => {
            setContext(source)
            setQuery('')
            setMode('EXPLAIN')
            ask.reset()
            document.getElementById('assistant-question')?.focus()
          }}
        />
      )}
    </AppShell>
  )
}
