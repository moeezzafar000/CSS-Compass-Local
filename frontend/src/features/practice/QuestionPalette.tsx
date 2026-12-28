import type { SaveStatus } from './answerSaver'

export type PaletteState = { answered: boolean; flagged: boolean; save?: SaveStatus }

/** How each save state reads aloud and on screen. */
const SAVE_WORDS: Record<SaveStatus, string> = {
  saved: 'saved',
  saving: 'saving',
  unsaved: 'not saved',
  conflict: 'needs your choice',
  rejected: 'not accepted',
}
const SAVE_MARKS: Record<SaveStatus, string> = {
  saved: ' ✓',
  saving: ' …',
  unsaved: ' !',
  conflict: ' !',
  rejected: ' !',
}

/** A mock paper's part: its heading, a short rule ("2 of 4 chosen") and its question indexes. */
export type PaletteGroup = { title: string; note?: string; items: number[] }

/** The numbered grid at the right of the quiz: answered, flagged, current, not answered. */
export function QuestionPalette({
  states,
  current,
  onGo,
  groups,
  labels,
}: {
  states: PaletteState[]
  current: number
  onGo: (index: number) => void
  /** Mock papers group the grid by part; otherwise one grid of every question. */
  groups?: PaletteGroup[]
  /** Paper numbers to show instead of 1, 2, 3 ... */
  labels?: string[]
}) {
  const answered = states.filter((s) => s.answered).length
  const flagged = states.filter((s) => s.flagged).length
  const count = (...kinds: SaveStatus[]) =>
    states.filter((s) => s.save && kinds.includes(s.save)).length
  const saving = count('saving')
  const notSaved = count('unsaved', 'conflict', 'rejected')
  const saved = states.filter((s) => s.answered && s.save === 'saved').length
  const all: PaletteGroup[] = groups ?? [{ title: '', items: states.map((_, i) => i) }]

  function cell(index: number) {
    const state = states[index]
    const label = labels?.[index] || String(index + 1)
    const save = state.save ?? 'saved'
    const trouble = save !== 'saved'
    const words = state.answered
      ? `answered, ${SAVE_WORDS[save]}`
      : `not answered${trouble ? `, ${SAVE_WORDS[save]}` : ''}`
    return (
      <li key={index}>
        <button
          type="button"
          onClick={() => onGo(index)}
          aria-current={index === current ? 'true' : undefined}
          aria-label={`Question ${label}, ${words}${state.flagged ? ', flagged' : ''}`}
          className={`h-9 w-full rounded-sm border text-sm ${
            index === current
              ? 'border-2 border-heading'
              : trouble
                ? 'border-warning'
                : 'border-line'
          } ${trouble ? 'bg-warning-surface' : state.answered ? 'bg-sage' : 'bg-surface'}`}
        >
          {label}
          {(state.answered || trouble) && <span aria-hidden="true">{SAVE_MARKS[save]}</span>}
          {state.flagged && <span aria-hidden="true"> ⚑</span>}
        </button>
      </li>
    )
  }

  return (
    <div className="space-y-3">
      <h2>Questions</h2>
      <p className="text-[13px] text-muted">
        {answered} answered · {flagged} flagged · {states.length - answered} not answered
      </p>
      <p className="text-[13px] text-muted">
        {saved} saved · {saving} saving · {notSaved} not saved
      </p>
      {all.map((group) => (
        <div key={group.title || 'all'} className="space-y-2">
          {group.title && (
            <p className="text-[13px]">
              <span className="font-medium text-heading">{group.title}</span>
              {group.note && <span className="text-muted"> · {group.note}</span>}
            </p>
          )}
          <ol className="grid grid-cols-5 gap-2">{group.items.map(cell)}</ol>
        </div>
      ))}
    </div>
  )
}
