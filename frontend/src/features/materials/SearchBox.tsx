import { useState, type FormEvent } from 'react'

import { Button } from '@/components/ui/Button'

/** Persistent label, a clear button and a Search button, as in the design. */
export function SearchBox({
  initial = '',
  helper,
  onSearch,
}: {
  initial?: string
  helper?: string
  onSearch: (text: string) => void
}) {
  const [text, setText] = useState(initial)

  function submit(event: FormEvent) {
    event.preventDefault()
    onSearch(text.trim())
  }

  return (
    <form onSubmit={submit} role="search" className="flex items-end gap-3">
      <div className="min-w-0 flex-1 space-y-1.5">
        <label htmlFor="library-search" className="block text-[15px] font-medium text-ink">
          Search the library
        </label>
        <div className="relative">
          <input
            id="library-search"
            type="search"
            value={text}
            maxLength={100}
            onChange={(event) => setText(event.target.value)}
            placeholder="Search titles and note text"
            className="h-10 w-full rounded-md border border-edge bg-surface px-3 text-[15px] text-ink placeholder:text-muted"
          />
        </div>
        {helper && <p className="text-[13px] text-muted">{helper}</p>}
      </div>
      <Button type="submit" disabled={text.trim() === ''}>
        Search
      </Button>
    </form>
  )
}
