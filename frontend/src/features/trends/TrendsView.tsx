import type { SourceQuestion, Trends } from '@/api/trends'
import { Alert } from '@/components/ui/Alert'
import { Card } from '@/components/ui/Card'
import { ProgressBar } from '@/components/ui/ProgressBar'

const RECENT = 5

function span(years: number[]): string {
  if (years.length === 0) return ''
  return years.length === 1 ? String(years[0]) : `${years[0]}–${years[years.length - 1]}`
}

/** FR-032: a question tagged with several topics is marked with an asterisk. */
function sources(questions: SourceQuestion[]): string {
  return questions
    .map((q) => {
      const name = q.question_no ? `${q.year} Q${q.question_no}` : `${q.year}`
      return q.topic_count > 1 ? `${name}*` : name
    })
    .join(', ')
}

/** FR-031: which papers were counted, the gaps between them, and what the counts cannot tell. */
function Inventory({ trends }: { trends: Trends }) {
  const { papers, missing_years: missing, unavailable, limitations } = trends
  return (
    <section aria-label="Paper inventory" className="space-y-3 rounded-lg border border-line p-4">
      <h2 className="text-[22px]">What was counted</h2>
      {papers.length > 0 && (
        <table className="w-full text-[15px]">
          <thead>
            <tr className="border-b border-line text-left text-muted">
              <th scope="col" className="pb-2 font-medium">
                Paper
              </th>
              <th scope="col" className="pb-2 text-right font-medium">
                Questions recorded
              </th>
              <th scope="col" className="pb-2 text-right font-medium">
                In the paper
              </th>
            </tr>
          </thead>
          <tbody>
            {papers.map((paper) => (
              <tr key={paper.year} className="border-b border-line">
                <th scope="row" className="py-2 text-left font-normal text-ink">
                  {paper.year}
                </th>
                <td className="text-right">{paper.questions}</td>
                <td className="text-right">{paper.expected_questions ?? 'Not recorded'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {missing.length > 0 && (
        <Alert tone="warning">
          <p className="font-medium">Incomplete inventory</p>
          <p>No paper is recorded for {missing.join(', ')}.</p>
        </Alert>
      )}
      {unavailable.length > 0 && (
        <div className="space-y-1">
          <p className="text-[15px] font-medium text-ink">Papers not available</p>
          <ul className="list-disc space-y-1 pl-5 text-[15px]">
            {unavailable.map((paper) => (
              <li key={paper.year}>
                {paper.year}: {paper.reason}
              </li>
            ))}
          </ul>
        </div>
      )}
      <ul className="list-disc space-y-1 pl-5 text-[13px] text-muted">
        {limitations.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </section>
  )
}

/** The ranking, bars and last-five-papers grid. A small inventory is ranked with a warning. */
export function TrendsView({ subject, trends }: { subject: string; trends: Trends }) {
  const { papers_counted: papers, paper_years: years, items } = trends
  const recent = years.slice(-RECENT)
  const basis = `${papers} ${subject} ${papers === 1 ? 'paper' : 'papers'}, ${span(years)}, ${trends.questions_counted} tagged questions.`

  if (papers === 0) {
    return (
      <div className="space-y-4">
        <Alert tone="info">{trends.message}</Alert>
        <Inventory trends={trends} />
      </div>
    )
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_340px]">
      <div className="space-y-6">
        <Alert tone="info">
          Based on {basis} Each topic is counted once per paper, however many questions it had.
        </Alert>
        {!trends.enough_data && (
          <Alert tone="warning">
            <p className="font-medium">Coverage warning</p>
            <p>{trends.message}</p>
          </Alert>
        )}
        <Card className="space-y-4">
          <h2>Papers in which each topic appeared</h2>
          <ol className="space-y-4">
            {items.map((item) => {
              const share = Math.round((item.count / papers) * 100)
              return (
                <li key={item.topic_id} className="space-y-2">
                  <div className="flex justify-between text-[15px] font-medium">
                    <span className="text-ink">
                      {item.rank}. {item.name}
                    </span>
                    <span className="text-heading">
                      {item.count} of {papers}
                    </span>
                  </div>
                  <ProgressBar
                    value={share}
                    label={`${item.name}: ${item.count} of ${papers} papers`}
                  />
                  <p className="text-xs text-muted">
                    {share}% of papers · {sources(item.questions)}
                  </p>
                  <p className="text-xs text-muted">
                    Score {item.score.toFixed(4)} = 0.7 × frequency {item.frequency.toFixed(4)} +
                    0.3 × recency {item.recency.toFixed(4)} · last seen {item.last_year}
                  </p>
                </li>
              )
            })}
          </ol>
          {trends.multi_topic_questions > 0 && (
            <p className="text-[13px] text-muted">
              * Tagged with more than one topic, so it counts under each of them (
              {trends.multi_topic_questions}{' '}
              {trends.multi_topic_questions === 1 ? 'question' : 'questions'}).
            </p>
          )}
          <p className="text-[13px] text-muted">
            Ranked by frequency (70%) and recency (30%), then paper count, then topic code. Each
            paper counts 1 / (1 + years before the latest paper) towards recency. Rule{' '}
            {trends.rule_version}.
          </p>
        </Card>
        <Card className="space-y-3">
          <h2>Appeared in the last {recent.length} papers</h2>
          <table className="w-full text-[15px]">
            <thead>
              <tr className="border-b border-line text-left text-muted">
                <th scope="col" className="pb-2 font-medium">
                  Topic
                </th>
                {recent.map((year) => (
                  <th key={year} scope="col" className="w-[72px] pb-2 text-center font-medium">
                    {year}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.topic_id} className="border-b border-line">
                  <th scope="row" className="py-2.5 text-left font-normal text-ink">
                    {item.name}
                  </th>
                  {recent.map((year) => {
                    const hit = item.years.includes(year)
                    return (
                      <td key={year} className="text-center">
                        <span aria-hidden="true">{hit ? '●' : '○'}</span>
                        <span className="sr-only">{hit ? 'Appeared' : 'Did not appear'}</span>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-[13px] text-muted">● Appeared ○ Did not appear</p>
        </Card>
      </div>
      <aside aria-label="About these numbers" className="space-y-5">
        <Inventory trends={trends} />
        <div className="space-y-1.5 border-t border-line pt-5">
          <p className="eyebrow">Papers tagged</p>
          <p className="font-display text-[40px] leading-[48px] text-heading">{papers}</p>
          <p className="text-xs text-muted">
            {subject}, {span(years)}
          </p>
        </div>
        <Alert tone="warning">
          <p className="font-medium">History, not a forecast</p>
          <p>A topic that appeared often may not appear next year. Study the full syllabus.</p>
        </Alert>
      </aside>
    </div>
  )
}
