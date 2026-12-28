/**
 * The word count the student sees. It must give the same number as the server
 * (backend/app/services/writing_rules.py), which enforces the limit: both count runs of
 * characters that are not whitespace, and "whitespace" is the same list on both sides.
 * data/fixtures/word_count_cases.json holds hand-counted cases that both test suites read.
 */
const WORD = /[^\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+/g

export function countWords(text: string): number {
  return text.match(WORD)?.length ?? 0
}

export interface WordStatus {
  count: number
  limit: number | null
  /** Words above the limit; 0 when within it or when there is no limit. */
  over: number
}

export function wordStatus(text: string, limit: number | null): WordStatus {
  const count = countWords(text)
  return { count, limit, over: limit !== null && count > limit ? count - limit : 0 }
}

const plural = (n: number, one: string, many: string) =>
  `${n.toLocaleString('en-GB')} ${n === 1 ? one : many}`

/** "412 words of 600", or "412 words" when the question has no limit. */
export function counterText({ count, limit }: WordStatus): string {
  const base = plural(count, 'word', 'words')
  return limit !== null ? `${base} of ${limit.toLocaleString('en-GB')}` : base
}

/** Why an answer cannot be saved as it stands, or null when it is within the limit. */
export function overLimitText({ over, limit }: WordStatus): string | null {
  if (limit === null || over === 0) return null
  return `${plural(over, 'word', 'words')} over the ${limit.toLocaleString('en-GB')}-word limit. This version is not saved: shorten it to save it.`
}
