import { Button } from '@/components/ui/Button'

import type { Answer, SaveStatus } from './answerSaver'

export interface UnsavedItem {
  id: string
  /** The question number the student sees. */
  label: string
  index: number
  status: SaveStatus
  /** The server's reason (rejected) or the other tab's answer in words (conflict). */
  note?: string
  theirs?: Answer
}

/**
 * The answers that are not safely saved, what happened to each and what the student can do.
 * Nothing here is ever thrown away without the student choosing it.
 */
export function UnsavedAnswers({
  items,
  trouble,
  busy,
  describe,
  onGo,
  onRetry,
  onUseSaved,
  onKeepMine,
  onDiscard,
}: {
  items: UnsavedItem[]
  trouble: 'network' | 'server' | null
  busy: boolean
  /** An answer in words, for the other tab's version. */
  describe: (index: number, answer: Answer) => string
  onGo: (index: number) => void
  onRetry: () => void
  onUseSaved: (id: string) => void
  onKeepMine: (id: string) => void
  onDiscard: (id: string) => void
}) {
  const waiting = items.some((i) => i.status === 'unsaved' || i.status === 'saving')
  return (
    <div className="space-y-3">
      {waiting && (
        <p>
          {trouble === 'network'
            ? 'Your connection seems to be down. '
            : trouble === 'server'
              ? 'The server is not answering right now. '
              : ''}
          {busy
            ? 'Saving now. '
            : 'These answers are kept on this page and are sent again automatically. '}
        </p>
      )}
      <ul className="space-y-2">
        {items.map((item) => (
          <li key={item.id} className="space-y-1">
            <p>
              <button
                type="button"
                className="font-semibold text-heading underline"
                onClick={() => onGo(item.index)}
              >
                Question {item.label}
              </button>
              {item.status === 'saving' && ': saving…'}
              {item.status === 'unsaved' && ': not saved yet.'}
              {item.status === 'conflict' &&
                `: another tab or device saved a different answer first${
                  item.theirs ? ` (${describe(item.index, item.theirs)})` : ''
                }. Nothing was overwritten.`}
              {item.status === 'rejected' &&
                `: the server did not accept this answer. ${item.note ?? ''}`}
            </p>
            {item.status === 'conflict' && (
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" onClick={() => onUseSaved(item.id)}>
                  Use the saved answer
                </Button>
                <Button variant="secondary" onClick={() => onKeepMine(item.id)}>
                  Replace it with mine
                </Button>
              </div>
            )}
            {item.status === 'rejected' && (
              <Button variant="secondary" onClick={() => onDiscard(item.id)}>
                Discard my answer
              </Button>
            )}
          </li>
        ))}
      </ul>
      {waiting && (
        <Button variant="secondary" onClick={onRetry}>
          Retry saving now
        </Button>
      )}
    </div>
  )
}
