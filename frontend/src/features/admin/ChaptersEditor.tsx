import { Button } from '@/components/ui/Button'
import { TextField } from '@/components/ui/TextField'

import { CHAPTERS_MAX, type ChapterValue } from './materialValues'

/** FR-062: the chapters of a book. Pages are optional; a blank row is ignored on save. */
export function ChaptersEditor({
  chapters,
  error,
  onChange,
}: {
  chapters: ChapterValue[]
  error?: string
  onChange: (chapters: ChapterValue[]) => void
}) {
  function edit(index: number, change: Partial<ChapterValue>) {
    onChange(chapters.map((row, i) => (i === index ? { ...row, ...change } : row)))
  }

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-medium text-ink">Chapters (optional)</legend>
      <p className="text-sm text-muted">
        List only the chapters you have checked. Leave this empty if they are not known: the book
        page then says the chapters are not recorded.
      </p>
      {chapters.map((row, index) => (
        <div key={index} className="flex items-end gap-2">
          <div className="flex-1">
            <TextField
              label={`Chapter ${index + 1} title`}
              value={row.title}
              onChange={(e) => edit(index, { title: e.target.value })}
            />
          </div>
          <div className="w-32">
            <TextField
              label={`Chapter ${index + 1} pages`}
              hint="Optional"
              value={row.pages}
              onChange={(e) => edit(index, { pages: e.target.value })}
            />
          </div>
          <Button
            type="button"
            variant="secondary"
            aria-label={`Remove chapter ${index + 1}`}
            onClick={() => onChange(chapters.filter((_, i) => i !== index))}
          >
            Remove
          </Button>
        </div>
      ))}
      {error && (
        <p role="alert" className="text-sm text-error">
          {error}
        </p>
      )}
      <Button
        type="button"
        variant="secondary"
        disabled={chapters.length >= CHAPTERS_MAX}
        onClick={() => onChange([...chapters, { title: '', pages: '' }])}
      >
        Add chapter
      </Button>
    </fieldset>
  )
}
