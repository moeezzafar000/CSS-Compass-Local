import { useState } from 'react'

import { materialErrorMessage } from './errors'
import { useToggleBookmark } from './useMaterials'

function Icon({ filled }: { filled: boolean }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill="none">
      <path
        d="M6 3h12v18l-6-4-6 4V3Z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
        fill={filled ? 'currentColor' : 'none'}
        fillOpacity={filled ? 0.18 : 0}
      />
    </svg>
  )
}

/** Save or unsave. The label always says the state, so colour is never the only cue. */
export function BookmarkButton({
  id,
  title,
  saved,
}: {
  id: string
  title: string
  saved: boolean
}) {
  const toggle = useToggleBookmark()
  const [failed, setFailed] = useState<string | null>(null)

  function onClick() {
    setFailed(null)
    toggle.mutate({ id, saved }, { onError: (error) => setFailed(materialErrorMessage(error)) })
  }

  return (
    <div className="shrink-0 text-right">
      <button
        type="button"
        onClick={onClick}
        disabled={toggle.isPending}
        aria-pressed={saved}
        aria-label={`${saved ? 'Remove bookmark:' : 'Bookmark:'} ${title}`}
        className={`inline-flex h-11 items-center gap-1.5 rounded-md px-3 text-[15px] font-medium disabled:opacity-50 ${
          saved ? 'bg-sage text-heading' : 'text-muted hover:bg-sage hover:text-heading'
        }`}
      >
        <Icon filled={saved} />
        {saved ? 'Saved' : 'Save'}
      </button>
      {failed && (
        <p role="alert" className="max-w-48 text-[13px] text-error">
          {failed}
        </p>
      )}
    </div>
  )
}
