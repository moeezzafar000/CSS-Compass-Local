import { Link } from 'react-router'

import type { Citation, Guidance } from '@/api/assistant'
import { Alert } from '@/components/ui/Alert'
import { Badge } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'

function SourceLink({ citation, quote }: { citation: Citation; quote?: string }) {
  if (citation.field === 'file')
    return <p className="text-sm text-muted">PDF source · {citation.title}</p>
  return (
    <Link
      to={`/study/materials/${citation.resource_id}`}
      state={quote ? { citedText: quote } : undefined}
      className="text-[13px] font-medium text-action underline underline-offset-2"
    >
      Source: {citation.title}
    </Link>
  )
}

/** Notes are markdown and excerpts are shown as plain text: drop heading and bold marks. */
function withoutMarkdownMarks(excerpt: string): string {
  return excerpt.replace(/^#{1,6}[ \t]+/gm, '').replace(/(\*{1,2})(?=\S)([^*\n]+?)(?<=\S)\1/g, '$2')
}

/** One API-25 answer. Labelled "Retrieved guidance" because nothing is generated (FR-042). */
export function GuidanceResult({
  guidance,
  followUp,
}: {
  guidance: Guidance
  followUp?: (source: Citation) => void
}) {
  const source = guidance.lead_citation ?? guidance.citations[0]
  const noContext = guidance.status === 'NO_CONTEXT'
  return (
    <section aria-label="Guidance" className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <Badge tone="info">{guidance.output_label}</Badge>
        <span className="text-[15px] text-muted">
          {guidance.topic.subject_name ? `${guidance.topic.subject_name} · ` : ''}
          {guidance.topic.name}
        </span>
      </div>
      {noContext ? (
        <Alert tone="warning">
          <strong className="block">
            {guidance.reading ? 'Source found in the library' : 'Insufficient evidence'}
          </strong>
          {guidance.guidance}
          <Link
            className="block pt-2 font-medium underline"
            to={
              '/study/search?subject=' + guidance.topic.subject_id + '&topic=' + guidance.topic.id
            }
          >
            Browse this topic
          </Link>
        </Alert>
      ) : (
        <p className="text-[15px] text-ink">{guidance.guidance}</p>
      )}

      {guidance.reading && (
        <Link
          className="block text-[15px] font-medium text-action underline underline-offset-2"
          to={`/study/materials/${guidance.reading.resource_id}`}
        >
          Open library source: {guidance.reading.title}
        </Link>
      )}
      {guidance.lead && guidance.lead_citation && (
        <section className="panel space-y-3">
          <p className="eyebrow">Answer from the reading</p>
          <blockquote className="font-serif text-xl">
            {withoutMarkdownMarks(guidance.lead)}
          </blockquote>
          <SourceLink citation={guidance.lead_citation} quote={guidance.lead} />
          {guidance.support?.map((point) => (
            <div key={point.text} className="mt-4 space-y-2 border-t border-line pt-4">
              <p className="eyebrow">Supporting evidence</p>
              <blockquote>{withoutMarkdownMarks(point.text)}</blockquote>
              <SourceLink citation={point.citation} quote={point.text} />
            </div>
          ))}
        </section>
      )}
      {source && followUp && guidance.mode === 'EXPLAIN' && (
        <button
          type="button"
          className="rounded-lg border border-action px-4 py-3 text-left font-medium text-action hover:bg-sage"
          onClick={() => followUp(source)}
        >
          Ask a follow-up about {source.title}
        </button>
      )}
      {guidance.suggestions.length > 0 && (
        <div className="space-y-3">
          <h2>Suggestions for your draft</h2>
          <p className="text-[13px] text-muted">
            Use these prompts to revise your own work. Your draft was not saved or changed.
          </p>
          <ul className="space-y-3">
            {guidance.suggestions.map((s, i) => (
              <li key={i}>
                <Card className="space-y-1.5">
                  <span className="block font-medium text-heading">{s.title}</span>
                  <p className="text-[15px] text-ink">{s.message}</p>
                  {s.resource && <SourceLink citation={s.resource} />}
                </Card>
              </li>
            ))}
          </ul>
        </div>
      )}

      {guidance.outline && (
        <Card className="space-y-4">
          <div className="space-y-1">
            <h2>{guidance.outline.title}</h2>
            <p className="text-[13px] text-muted">{guidance.outline.note}</p>
          </div>
          <ol className="list-decimal space-y-4 pl-5">
            {guidance.outline.sections.map((section) => (
              <li key={section.heading} className="space-y-1">
                <span className="font-medium text-heading">{section.heading}</span>
                <p className="text-[15px] text-muted">{section.guidance}</p>
                {section.points.length > 0 && (
                  <ul className="list-decimal space-y-3 pt-2 pl-5">
                    {section.points.map((point, index) => (
                      <li key={`${point.citation.resource_id}-${index}`}>
                        <p className="text-[15px] text-ink">“{point.text}”</p>
                        <SourceLink citation={point.citation} quote={point.text} />
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ol>
        </Card>
      )}

      {guidance.passages.length > 0 && (
        <details className="panel">
          <summary className="font-medium">
            Passages from approved material ({guidance.passages.length})
          </summary>
          {guidance.passages.map((p, i) => (
            <div className="space-y-3 border-t border-line py-4" key={i}>
              <blockquote className="whitespace-pre-line">
                {withoutMarkdownMarks(p.excerpt)}
              </blockquote>
              <SourceLink citation={p} quote={p.excerpt} />
            </div>
          ))}
        </details>
      )}
    </section>
  )
}
