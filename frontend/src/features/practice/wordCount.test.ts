import { describe, expect, it } from 'vitest'

import cases from '../../../../data/fixtures/word_count_cases.json'

import { counterText, countWords, overLimitText, wordStatus } from './wordCount'

describe('countWords agrees with the server on the shared cases (FR-013)', () => {
  it.each(cases.cases)('$name', ({ text, words }) => {
    expect(countWords(text)).toBe(words)
  })

  it.each([1, 499, 500, 501, 599, 600, 601, 2999, 3000, 3001])('counts exactly %i words', (n) => {
    expect(countWords(Array(n).fill('word').join(' '))).toBe(n)
    expect(countWords('word '.repeat(n))).toBe(n)
    expect(countWords(Array(n).fill('word.').join('\n') + '\n\n')).toBe(n)
  })
})

describe('the limit wording', () => {
  it('shows the count against the limit', () => {
    expect(counterText(wordStatus('one two three', 600))).toBe('3 words of 600')
    expect(counterText(wordStatus('one', 600))).toBe('1 word of 600')
    expect(counterText(wordStatus('', 3000))).toBe('0 words of 3,000')
    expect(counterText(wordStatus('one two', null))).toBe('2 words')
  })

  it('is silent at the limit and speaks one word over it', () => {
    const text = (n: number) => Array(n).fill('w').join(' ')
    expect(overLimitText(wordStatus(text(600), 600))).toBeNull()
    expect(overLimitText(wordStatus(text(601), 600))).toMatch(/^1 word over the 600-word limit/)
    expect(overLimitText(wordStatus(text(3001), 3000))).toMatch(/^1 word over the 3,000-word limit/)
    expect(overLimitText(wordStatus(text(510), 500))).toMatch(/^10 words over the 500-word limit/)
    expect(overLimitText(wordStatus(text(99999), null))).toBeNull()
  })
})
