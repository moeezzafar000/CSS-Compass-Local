import { useQuery } from '@tanstack/react-query'

import { getPaperResults, type PaperSectionResult } from '@/api/mockPapers'
import { Alert } from '@/components/ui/Alert'
import { Card } from '@/components/ui/Card'

import { practiceErrorMessage } from './errors'

function answeredText(section: PaperSectionResult): string {
  const missing = section.unanswered_required
  const base = `${section.answered} answered`
  return missing > 0 ? `${base}, ${missing} short of ${section.attempt}` : base
}

function markText(section: PaperSectionResult): string {
  if (section.mark !== null) return `${section.mark} / ${section.max_mark}`
  // A part with unmarked answers shows only the marks that exist, with their own denominator.
  if (section.marked_mark !== null && section.unmarked > 0) {
    return `${section.marked_mark} / ${section.marked_max} marked, ${section.unmarked} unmarked`
  }
  if (section.unmarked > 0 || section.awaiting_mark > 0) return 'Not marked yet'
  return 'No mark yet'
}

/** A marked mock paper, part by part (server-computed). Never fills a missing mark with 0.
 * Until every mark exists it shows a provisional subtotal with its own denominator. */
export function PaperScore({ attemptId }: { attemptId: string }) {
  const query = useQuery({
    queryKey: ['attempt', attemptId, 'paper-results'],
    queryFn: ({ signal }) => getPaperResults(attemptId, signal),
  })
  if (query.isPending) return null
  if (query.isError) return <Alert tone="error">{practiceErrorMessage(query.error)}</Alert>
  const data = query.data
  return (
    <Card className="space-y-4">
      <h2>Your paper by part</h2>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[24rem] text-left text-[15px]">
          <thead className="text-[13px] text-muted">
            <tr>
              <th className="pb-2 font-medium">Part</th>
              <th className="pb-2 font-medium">Answers</th>
              <th className="pb-2 text-right font-medium">Marks</th>
            </tr>
          </thead>
          <tbody>
            {data.sections.map((section) => (
              <tr key={section.key} className="border-t border-line">
                <td className="py-2 text-heading">{section.title}</td>
                <td className="py-2 text-muted">{answeredText(section)}</td>
                <td className="py-2 text-right tabular-nums">{markText(section)}</td>
              </tr>
            ))}
            <tr className="border-t-2 border-line font-medium">
              <td className="py-2 text-heading">Paper total</td>
              <td />
              <td className="py-2 text-right tabular-nums">
                {data.total_mark !== null
                  ? `${data.total_mark} / ${data.total_max}`
                  : `No total (out of ${data.total_max})`}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      {data.subtotal && data.total_mark === null && (
        <p className="text-[15px] text-heading" data-testid="paper-subtotal">
          <span className="font-medium">So far: </span>
          {data.subtotal.summary}
        </p>
      )}
      <p className="text-[13px] text-muted">{data.message}</p>
      <p className="text-[13px] text-muted">
        Optional questions you did not choose are excluded. Skipped objective answers earn zero.
        Incomplete writing sections show a subtotal. AI writing estimates are for practice only.
      </p>
    </Card>
  )
}
