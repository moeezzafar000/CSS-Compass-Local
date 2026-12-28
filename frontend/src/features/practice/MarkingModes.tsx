import { Card } from '@/components/ui/Card'

import { markingNote } from './markingNote'

// One row per assessment mode (SRS Table 116). The quiz repeats the note on each question.
const MODES = [
  { types: 'Multiple choice', note: markingNote({ type: 'MCQ', marking_mode: 'AUTOMATIC' }) },
  { types: 'Short answers', note: markingNote({ type: 'SHORT', marking_mode: 'AUTOMATIC' }) },
  {
    types: 'Descriptive, analytical and comprehension',
    note: markingNote({ type: 'DESCRIPTIVE', marking_mode: 'FEEDBACK_ONLY' }),
  },
  { types: 'Essay and précis', note: markingNote({ type: 'ESSAY', marking_mode: 'REVIEWER' }) },
]

/** How each question type is assessed, shown before the student starts (FR-047, D51). */
export function MarkingModes() {
  return (
    <Card className="space-y-3">
      <p className="eyebrow">How answers are marked</p>
      <dl className="space-y-2 text-[13px]">
        {MODES.map((mode) => (
          <div key={mode.types}>
            <dt className="font-semibold text-ink">{mode.types}</dt>
            <dd className="text-muted">{mode.note}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}
