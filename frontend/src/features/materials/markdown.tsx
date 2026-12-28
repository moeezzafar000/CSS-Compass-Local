import { Fragment, type ReactNode } from 'react'

import { slug } from './markdownHeadings'

/**
 * A small, safe Markdown reader for study notes: headings, paragraphs, lists, quotes, bold,
 * italic, code and http(s) links. It builds React elements only (never HTML strings), so note
 * text cannot inject markup or scripts.
 */

const INLINE = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[[^\]]+\]\([^)\s]+\))/g

function inline(text: string): ReactNode[] {
  return text.split(INLINE).map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4)
      return <strong key={index}>{part.slice(2, -2)}</strong>
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2)
      return <code key={index}>{part.slice(1, -1)}</code>
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2)
      return <em key={index}>{part.slice(1, -1)}</em>
    const link = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(part)
    if (link && /^https?:\/\//i.test(link[2]!)) {
      return (
        <a key={index} href={link[2]} rel="noopener noreferrer" className="underline">
          {link[1]}
        </a>
      )
    }
    return <Fragment key={index}>{part}</Fragment>
  })
}

export function Markdown({ source }: { source: string }) {
  const used = new Set<string>()
  const blocks: ReactNode[] = []
  const lines = source.replace(/\r\n?/g, '\n').split('\n')
  let paragraph: string[] = []
  let list: { ordered: boolean; items: string[] } | null = null
  let quote: string[] = []

  const flush = () => {
    const key = blocks.length
    if (paragraph.length) blocks.push(<p key={key}>{inline(paragraph.join(' '))}</p>)
    if (list) {
      const items = list.items.map((item, i) => <li key={i}>{inline(item)}</li>)
      blocks.push(list.ordered ? <ol key={key}>{items}</ol> : <ul key={key}>{items}</ul>)
    }
    if (quote.length) blocks.push(<blockquote key={key}>{inline(quote.join(' '))}</blockquote>)
    paragraph = []
    list = null
    quote = []
  }

  for (const raw of lines) {
    const line = raw.trimEnd()
    const heading = /^(#{1,3})\s+(.*\S)\s*$/.exec(line)
    const bullet = /^\s*[-*]\s+(.*)$/.exec(line)
    const numbered = /^\s*\d+[.)]\s+(.*)$/.exec(line)
    const quoted = /^>\s?(.*)$/.exec(line)
    if (line.trim() === '') flush()
    else if (heading) {
      flush()
      const level = heading[1]!.length
      const text = heading[2]!
      const key = blocks.length
      if (level === 1) blocks.push(<h2 key={key}>{inline(text)}</h2>)
      else if (level === 2)
        blocks.push(
          <h2 key={key} id={slug(text, used)}>
            {inline(text)}
          </h2>,
        )
      else blocks.push(<h3 key={key}>{inline(text)}</h3>)
    } else if (bullet || numbered) {
      const ordered = !bullet
      if (!list || list.ordered !== ordered) {
        flush()
        list = { ordered, items: [] }
      }
      list.items.push((bullet ?? numbered)![1]!)
    } else if (quoted) {
      if (!quote.length) flush()
      quote.push(quoted[1]!)
    } else {
      if (list || quote.length) flush()
      paragraph.push(line.trim())
    }
  }
  flush()
  return (
    <div className="space-y-6 font-serif text-[18px] leading-8 text-ink [&_blockquote]:border-l-2 [&_blockquote]:border-[var(--accent-decorative)] [&_blockquote]:pl-6 [&_blockquote]:italic [&_code]:rounded-sm [&_code]:bg-sage [&_code]:px-1 [&_h2]:scroll-mt-6 [&_h2]:pt-4 [&_ol]:list-decimal [&_ol]:pl-6 [&_ul]:list-disc [&_ul]:pl-6">
      {blocks}
    </div>
  )
}
