import { useState } from 'react'
import { Link } from 'react-router'
import { compareDraft, type DraftPreview, type ResultItem } from '@/api/attempts'
import { ApiError } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { countWords } from './wordCount'

/** Show a short contiguous edit verbatim. Longer rewrites stay in the two panes. */
function ChangedWords({ before, after }: { before: string; after: string }) {
  const oldWords = before.trim().split(/\s+/)
  const newWords = after.trim().split(/\s+/)
  let left = 0
  while (left < oldWords.length && oldWords[left] === newWords[left]) left++
  let right = 0
  while (
    right < Math.min(oldWords.length, newWords.length) - left &&
    oldWords[oldWords.length - right - 1] === newWords[newWords.length - right - 1]
  )
    right++
  const removed = oldWords.slice(left, oldWords.length - right).join(' ')
  const added = newWords.slice(left, newWords.length - right).join(' ')
  if ((!removed && !added) || removed.length + added.length > 140) return null
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm wrap-anywhere">
      <span className="font-medium">
        {removed && added ? 'Edited words' : removed ? 'Removed' : 'Added'}
      </span>
      {removed && <del className="rounded-md bg-error-surface px-2 py-1 text-error">{removed}</del>}
      {added && <ins className="rounded-md bg-success-surface px-2 py-1 text-success">{added}</ins>}
    </div>
  )
}

export function RevisionDesk({ item, attemptId }: { item: ResultItem; attemptId: string }) {
  const original = item.answer_text ?? ''
  const [draft, edit] = useState(original)
  const [pending, wait] = useState(false)
  const [error, fail] = useState('')
  const [result, show] = useState<DraftPreview>()
  const limit = Math.min(600, item.writing_check?.word_limit || 600)
  const words = countWords(draft)
  const unchanged = draft.trim() === original.trim()
  function change(text: string) {
    edit(text)
    show(undefined)
    fail('')
  }
  async function compare() {
    wait(true)
    fail('')
    show(undefined)
    try {
      show(await compareDraft(attemptId, item.question_id, draft))
    } catch (err) {
      fail(err instanceof ApiError ? err.message : 'Could not compare this draft. Try again.')
    } finally {
      wait(false)
    }
  }
  return (
    <section className="space-y-5" aria-label="Revision comparison">
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="min-w-0 rounded-xl border border-line p-4">
          <p className="eyebrow mb-3">Submitted answer</p>
          <p className="font-serif text-lg leading-8 whitespace-pre-wrap wrap-anywhere">
            {original}
          </p>
        </div>
        <div className="min-w-0 space-y-2">
          <label className="block font-medium text-heading">
            Working draft
            <textarea
              rows={5}
              className="mt-2 block min-h-44 w-full resize-y rounded-xl border border-edge bg-surface p-4 font-serif text-lg leading-8 text-ink"
              value={draft}
              disabled={pending}
              onChange={(e) => change(e.target.value)}
              maxLength={20000}
            />
          </label>
          <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
            <span className={words > limit ? 'text-error' : 'text-muted'}>
              {words} / {limit} words
            </span>
            <button
              type="button"
              className="text-action underline"
              disabled={pending || draft === original}
              onClick={() => change(original)}
            >
              Restore original
            </button>
          </div>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <Button
          type="button"
          disabled={pending || unchanged || !words || words > limit}
          onClick={compare}
        >
          {pending ? 'Comparing…' : 'Check my revision'}
        </Button>
        <p className="max-w-lg text-sm text-muted">
          The same saved question and rubric guide both checks. This draft stays on this computer
          and is discarded when you leave the page. Your submission and progress stay unchanged.
        </p>
      </div>
      {error && (
        <p role="alert" className="text-error">
          {error}
        </p>
      )}
      <div aria-live="polite">
        {result && (
          <div className="space-y-3 rounded-xl border border-edge bg-surface p-5 wrap-anywhere">
            <p className="eyebrow">What changed</p>
            <ChangedWords before={original} after={draft} />
            <h3 className="font-serif text-xl text-heading">{result.change}</h3>
            {result.mark != null && (
              <p className="font-medium tabular-nums">
                Draft estimate {result.mark} / {item.max_mark} · Saved mark {item.mark ?? '—'} /{' '}
                {item.max_mark}
              </p>
            )}
            {result.passages[0] && (
              <blockquote className="border-l-2 border-brass pl-4 font-serif italic">
                {result.passages[0].quote}
              </blockquote>
            )}
            <p>{result.next_step}</p>
            {result.resource_links.map((link) => (
              <Link className="line-link block" key={link.id} to={'/study/materials/' + link.id}>
                Read · {link.title}
              </Link>
            ))}
          </div>
        )}
      </div>
    </section>
  )
}
