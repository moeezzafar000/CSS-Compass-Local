import type { RubricDetail } from '@/api/admin'
import type { Subject } from '@/api/materials'

import { label } from './format'
import { nameOf, useResourceNames, useSourceNames } from './useNames'

/** Read view of one rubric version (admin routes only). */
export function RubricView({
  rubric,
  subject,
}: {
  rubric: RubricDetail
  subject?: Pick<Subject, 'name' | 'code'>
}) {
  const sources = useSourceNames()
  const linked = rubric.concepts.some((c) => c.resource_ids.length > 0)
  const resources = useResourceNames(linked ? rubric.subject_id : '')
  const facts: [string, string][] = [
    ['Question type', label(rubric.question_type)],
    ['Subject', subject ? `${subject.name} (${subject.code})` : 'Unknown subject'],
    ['Sources', rubric.source_refs.map((id) => nameOf(sources, id, 'Unknown source')).join(', ')],
    ['Authorship', 'Team-written practice rubric, not an FPSC scheme'],
  ]
  if (rubric.approved_at) facts.push(['Approved', new Date(rubric.approved_at).toLocaleString()])
  return (
    <div className="space-y-5 rounded-lg border border-line bg-surface p-5 text-sm">
      <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[12rem_1fr]">
        {facts.map(([term, value]) => (
          <div key={term} className="contents">
            <dt className="text-muted">{term}</dt>
            <dd className="break-all">{value}</dd>
          </div>
        ))}
      </dl>
      {rubric.model_answer && (
        <div>
          <h2 className="text-xl">Model answer</h2>
          <p className="whitespace-pre-wrap">{rubric.model_answer}</p>
        </div>
      )}
      {rubric.concepts.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-xl">Concepts</h2>
          <ol aria-label="Concepts" className="space-y-3">
            {rubric.concepts.map((concept, i) => (
              <li key={concept.id} className="space-y-1 rounded-md border border-line p-3">
                <p className="font-medium">{concept.description}</p>
                <p className="text-muted">Weight {concept.weight}</p>
                <ul aria-label={`Aliases of concept ${i + 1}`} className="list-disc pl-5">
                  {concept.aliases.map((alias) => (
                    <li key={alias}>{alias}</li>
                  ))}
                </ul>
                {concept.caution_rules.length > 0 && (
                  <ul aria-label={`Caution rules of concept ${i + 1}`} className="list-disc pl-5">
                    {concept.caution_rules.map((rule) => (
                      <li key={rule.id}>
                        {label(rule.kind)}: {rule.phrase}
                      </li>
                    ))}
                  </ul>
                )}
                {concept.resource_ids.length > 0 && (
                  <p className="break-all text-muted">
                    Resources:{' '}
                    {concept.resource_ids
                      .map((id) => nameOf(resources, id, 'Unavailable study material'))
                      .join(', ')}
                  </p>
                )}
              </li>
            ))}
          </ol>
        </div>
      )}
      {rubric.human_criteria.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-xl">Human criteria</h2>
          <ul aria-label="Human criteria" className="space-y-3">
            {rubric.human_criteria.map((criterion) => (
              <li key={criterion.id} className="space-y-1 rounded-md border border-line p-3">
                <p className="font-medium">
                  {criterion.name} (0 to {criterion.max})
                </p>
                <ul className="pl-1">
                  {Object.entries(criterion.anchors).map(([score, text]) => (
                    <li key={score}>
                      <strong>{score}:</strong> {text}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
