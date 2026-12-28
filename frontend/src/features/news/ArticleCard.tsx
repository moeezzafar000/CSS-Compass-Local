import { Link } from 'react-router'

import type { Article } from '@/api/news'
import { CATEGORY_LABELS } from '@/api/news'
import { Badge } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'

import { shortDate } from './format'

/** One reviewed item: headline, short text, category, and where it came from. */
export function ArticleCard({ article }: { article: Article }) {
  return (
    <Card className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[13px] text-muted">{shortDate(article.published_at)}</p>
        <Badge tone="success">Reviewed</Badge>
      </div>
      <h2 className="text-2xl">{article.title}</h2>
      <p className="text-ink">{article.text}</p>
      <p className="text-[13px] text-muted">
        {article.text_kind === 'SUMMARY' ? 'Summary written by staff' : 'Excerpt from the source'}
        {' · '}
        {article.categories.map((c) => CATEGORY_LABELS[c]).join(', ')}
      </p>
      {article.subjects && article.subjects.length > 0 && (
        <p className="text-[13px] text-muted">
          Related subjects:{' '}
          {article.subjects.map((subject, i) => (
            <span key={subject.id}>
              {i > 0 && ', '}
              <Link
                to={`/study/subjects/${subject.id}`}
                className="font-medium text-action underline underline-offset-2"
              >
                {subject.name}
              </Link>
            </span>
          ))}
        </p>
      )}
      <p className="border-t border-brass pt-2 text-xs text-muted">
        Source: {article.source_name}, {shortDate(article.published_at)}
        {article.reviewed_at ? ` · Reviewed ${shortDate(article.reviewed_at)}` : ''}
      </p>
      <a
        href={article.source_url}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={`Read at the source: ${article.title}`}
        className="inline-block font-medium text-action underline underline-offset-2"
      >
        Read at the source
      </a>
    </Card>
  )
}
