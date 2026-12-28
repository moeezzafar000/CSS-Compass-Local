import { useQuery } from '@tanstack/react-query'

import { getPaperPreview, type PaperLayout, type PaperSection } from '@/api/mockPapers'
import { Alert } from '@/components/ui/Alert'

import { practiceErrorMessage } from './errors'
import { formatMinutes } from './paper'

function sectionSummary(section: PaperSection): string {
  const questions = `${section.question_count} ${section.question_count === 1 ? 'question' : 'questions'}`
  const rule = section.compulsory ? 'all compulsory' : `attempt ${section.attempt}`
  const time = section.minutes ? `, collected after ${formatMinutes(section.minutes)}` : ''
  return `${questions}, ${rule}, ${section.max_mark} marks${time}`
}

/** The paper's parts as the FPSC sets them, from the server (no questions shown). */
export function PaperOutline({ layout }: { layout: PaperLayout }) {
  return (
    <div className="space-y-3">
      <p className="eyebrow">{layout.full_size ? 'Full-length practice' : 'Reduced practice'}</p>
      <p className="text-[15px] text-ink">
        <strong>{layout.total_marks} marks</strong> in {formatMinutes(layout.total_minutes)}
      </p>
      <ul className="space-y-2">
        {layout.sections.map((section) => (
          <li key={section.key} className="rounded-md border border-line bg-surface p-3">
            <span className="block font-medium text-heading">{section.title}</span>
            <span className="block text-[13px] text-muted">{sectionSummary(section)}</span>
          </li>
        ))}
      </ul>
      {layout.notes.map((note) => (
        <Alert key={note} tone="info">
          {note}
        </Alert>
      ))}
    </div>
  )
}

/** SCR-06 mock-paper choice: what the paper for this subject looks like right now. */
export function PaperPreviewCard({ subjectId }: { subjectId: string }) {
  const preview = useQuery({
    queryKey: ['mock-paper', subjectId],
    queryFn: ({ signal }) => getPaperPreview(subjectId, signal),
    enabled: subjectId !== '',
  })
  if (!subjectId)
    return <p className="text-[13px] text-muted">Choose a subject to see its paper.</p>
  if (preview.isPending) return <p className="text-[13px] text-muted">Loading the paper layout…</p>
  if (preview.isError) return <Alert tone="error">{practiceErrorMessage(preview.error)}</Alert>
  return <PaperOutline layout={preview.data.layout} />
}
