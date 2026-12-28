import { useRef, type KeyboardEvent } from 'react'

export interface TabItem {
  id: string
  label: string
}

/** Subject tabs: selected = forest text and a 2 px rule. Arrow keys, Home and End move. */
export function Tabs({
  label,
  tabs,
  selected,
  onSelect,
  panelId,
}: {
  label: string
  tabs: TabItem[]
  selected: string
  onSelect: (id: string) => void
  panelId: string
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([])

  function onKeyDown(event: KeyboardEvent, index: number) {
    const last = tabs.length - 1
    const target =
      event.key === 'ArrowRight'
        ? (index + 1) % tabs.length
        : event.key === 'ArrowLeft'
          ? (index - 1 + tabs.length) % tabs.length
          : event.key === 'Home'
            ? 0
            : event.key === 'End'
              ? last
              : null
    if (target === null) return
    event.preventDefault()
    refs.current[target]?.focus()
    onSelect(tabs[target]!.id)
  }

  return (
    <div role="tablist" aria-label={label} className="flex flex-wrap border-b border-line">
      {tabs.map((tab, index) => {
        const active = tab.id === selected
        return (
          <button
            key={tab.id || 'all'}
            ref={(node) => {
              refs.current[index] = node
            }}
            type="button"
            role="tab"
            id={`tab-${tab.id || 'all'}`}
            aria-selected={active}
            aria-controls={panelId}
            tabIndex={active ? 0 : -1}
            onClick={() => onSelect(tab.id)}
            onKeyDown={(event) => onKeyDown(event, index)}
            className={`-mb-px h-11 border-b-2 px-4 text-[15px] font-medium ${
              active
                ? 'border-action text-heading'
                : 'border-transparent text-muted hover:text-heading'
            }`}
          >
            {tab.label}
          </button>
        )
      })}
    </div>
  )
}
