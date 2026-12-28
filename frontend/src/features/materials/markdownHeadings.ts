export interface Heading {
  id: string
  text: string
}

export function slug(text: string, used: Set<string>): string {
  const base =
    text
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '') || 'section'
  let id = base
  for (let n = 2; used.has(id); n += 1) id = `${base}-${n}`
  used.add(id)
  return id
}

/** The level 2 headings, for the "On this page" list. */
export function headingsOf(markdown: string): Heading[] {
  const used = new Set<string>()
  return markdown
    .split('\n')
    .filter((line) => /^##\s+\S/.test(line))
    .map((line) => {
      const text = line.replace(/^##\s+/, '').trim()
      return { id: slug(text, used), text }
    })
}
