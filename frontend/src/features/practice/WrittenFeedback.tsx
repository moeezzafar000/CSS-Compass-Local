import { useState } from 'react'
import { Link } from 'react-router'

import type { ResultItem, WritingCheckRow } from '@/api/attempts'
import { Badge, type BadgeTone } from '@/components/ui/Badge'
import { ButtonLink } from '@/components/ui/Button'
import { RevisionDesk } from './RevisionDesk'
import { Tabs } from '@/features/lectures/Tabs'

type TabId = 'evidence' | 'answer' | 'writing' | 'revise'

const CHECK_TONE: Record<string, BadgeTone> = { ok: 'success', advise: 'warning', info: 'neutral' }
const CHECK_TEXT: Record<string, string> = { ok: 'Fine', advise: 'Check', info: 'Note' }

function CheckRow({ row }: { row: WritingCheckRow }) {
  return (
    <li className="space-y-1 border-b border-line pb-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="font-medium text-heading">{row.label}</span>
        <span className="flex items-center gap-3">
          <span className="tabular-nums">{row.value}</span>
          <Badge tone={CHECK_TONE[row.status] ?? 'neutral'}>
            {CHECK_TEXT[row.status] ?? 'Note'}
          </Badge>
        </span>
      </div>
      <p className="text-[14px] text-muted">{row.detail}</p>
    </li>
  )
}

/** Writing check tab (Figma 48-768): counts and layout only, never a mark. */
function WritingTab({ item }: { item: ResultItem }) {
  const check = item.writing_check
  if (!check) return <p className="text-muted">No writing check for this answer.</p>
  return (
    <div className="space-y-4">
      <p className="text-muted">
        These suggestions cover length and structure. A reviewer can help with reasoning and factual
        accuracy.
      </p>
      <ul className="space-y-3">
        {check.checks.map((row) => (
          <CheckRow key={row.label} row={row} />
        ))}
      </ul>
      <div className="space-y-2 rounded-lg bg-sage p-5">
        <p className="eyebrow">
          {check.kind === 'ESSAY'
            ? 'Essay outline'
            : check.kind === 'PRECIS'
              ? 'Précis steps'
              : 'Answer outline'}
        </p>
        <ol className="list-decimal space-y-1 pl-5 text-[15px]">
          {check.outline.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </div>
    </div>
  )
}

export function WrittenFeedback({
  item,
  index,
  attemptId,
}: {
  item: ResultItem
  index: number
  attemptId?: string
}) {
  const estimated = item.mark !== null
  const guided = item.item_status === 'FEEDBACK_READY' || item.item_status === 'GUIDANCE_ONLY'
  const [tab, setTab] = useState<TabId>(guided ? 'evidence' : 'writing')
  const [selected, select] = useState(0)
  const passages = item.passages ?? []
  const focus = tab === 'evidence' ? passages[selected] : null
  const chars = Array.from(item.answer_text ?? '')
  const tabs = [
    ...(guided ? [{ id: 'evidence', label: 'Feedback' }] : []),
    ...(guided && attemptId ? [{ id: 'revise', label: 'Compare a revision' }] : []),
    { id: 'answer', label: 'Your full answer' },
    { id: 'writing', label: 'Writing check' },
  ]
  const prefix = 'q' + index + '-'
  const unavailable = item.item_status === 'FEEDBACK_UNAVAILABLE'
  return (
    <div className="min-w-0 space-y-5 wrap-anywhere">
      <div className="rounded-xl border border-line border-l-4 border-l-brass bg-sage p-5">
        {estimated && (
          <div className="mb-3 flex flex-wrap items-center gap-2 text-xs font-medium text-muted">
            <span className="rounded-full bg-surface px-3 py-1">AI practice estimate</span>
            <span>
              {item.mark} / {item.max_mark} marks
            </span>
          </div>
        )}
        <p className="eyebrow mb-2">
          {guided || estimated
            ? 'What to improve next'
            : unavailable
              ? 'Written feedback unavailable'
              : item.item_status === 'NOT_MARKED'
                ? 'Journal entry saved'
                : 'Not graded automatically'}
        </p>
        <p className="font-medium text-heading">
          {guided || estimated || unavailable
            ? (item.next_step ?? 'Your answer is saved. You can request a review below.')
            : 'Review the writing checks or ask for a human review below.'}
        </p>
        {estimated &&
          item.feedback
            .filter((line) => line !== item.next_step)
            .map((line) => (
              <p key={line} className="mt-2 text-sm leading-6 text-muted">
                {line}
              </p>
            ))}
        {guided && (
          <p className="mt-2 text-sm text-muted">
            Check facts against the reading. A passage match alone cannot verify a claim.
          </p>
        )}
        {item.resource_links?.map((r) => (
          <Link className="line-link mt-3 block w-fit" key={r.id} to={'/study/materials/' + r.id}>
            Read · {r.title}
          </Link>
        ))}
      </div>
      <Tabs
        label="Feedback sections"
        tabs={tabs.map((t) => ({ ...t, id: prefix + t.id }))}
        selected={prefix + tab}
        onSelect={(id) => setTab(id.slice(prefix.length) as TabId)}
        panelId={prefix + 'panel'}
      />
      <div
        role="tabpanel"
        id={prefix + 'panel'}
        aria-labelledby={'tab-' + prefix + tab}
        className={tab === 'answer' || tab === 'revise' ? '' : 'grid min-w-0 gap-6 lg:grid-cols-2'}
      >
        {guided && attemptId && (
          <div hidden={tab !== 'revise'}>
            <RevisionDesk item={item} attemptId={attemptId} />
          </div>
        )}
        {tab !== 'revise' && (
          <div className="min-w-0 wrap-anywhere">
            <p className="eyebrow mb-3">Your answer</p>
            <p className="font-serif text-lg leading-8 whitespace-pre-wrap">
              {focus ? (
                <>
                  {chars.slice(0, focus.start).join('')}
                  <mark
                    data-testid="evidence-mark"
                    className="rounded-sm bg-warning-surface text-heading underline decoration-brass underline-offset-4"
                  >
                    {chars.slice(focus.start, focus.end).join('')}
                  </mark>
                  {chars.slice(focus.end).join('')}
                </>
              ) : (
                item.answer_text
              )}
            </p>
          </div>
        )}
        {tab === 'writing' && <WritingTab item={item} />}
        {tab === 'evidence' && (
          <div className="space-y-4">
            {passages.map((p, i) => (
              <section
                key={i}
                className={
                  'space-y-2 rounded-xl border p-4 wrap-anywhere ' +
                  (selected === i ? 'border-brass bg-warning-surface' : 'border-line')
                }
              >
                <p className="font-semibold text-heading">{p.heading}</p>
                <blockquote className="font-serif italic">“{p.quote}”</blockquote>
                {p.advice !== item.next_step && <p>{p.advice}</p>}
                <button
                  type="button"
                  className="py-2 font-medium text-action underline"
                  aria-pressed={selected === i}
                  onClick={() => select(i)}
                >
                  {selected === i ? 'Highlighted in your answer' : 'Show in my answer'}
                </button>
              </section>
            ))}
            {!passages.length && <p>Try a claim, a supporting fact and a sentence linking them.</p>}
            <ButtonLink to="/practice/guided" variant="secondary">
              Try another exercise
            </ButtonLink>
          </div>
        )}
      </div>
    </div>
  )
}
