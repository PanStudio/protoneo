import { describe, expect, it } from 'vitest'
import { questionHint, questionTitle, scaleOptions } from './words'

describe('worksheet words', () => {
  it('drops the flag the card prints beside the question', () => {
    expect(questionTitle('Reasons to Accept (required)')).toBe('Reasons to Accept')
    expect(questionTitle('Confidence Level (Optional) ')).toBe('Confidence Level')
    expect(questionTitle('Overall merit (1 to 5)')).toBe('Overall merit (1 to 5)')
  })

  it('drops the question said again at the start of its instructions', () => {
    expect(questionHint('Reasons to Accept (required)', 'Reasons to Accept Please list all of the positive aspects.')).toBe('Please list all of the positive aspects.')
    expect(questionHint('Writing Quality', 'Writing Quality (required): Rate the prose.')).toBe('Rate the prose.')
  })

  it('keeps instructions that only share a prefix, or say nothing more', () => {
    expect(questionHint('Reasons to Accept', 'Reasons to Accepted papers are listed.')).toBe('Reasons to Accepted papers are listed.')
    expect(questionHint('Reproducibility', 'Reproducibility')).toBe('Reproducibility')
    expect(questionHint('Reproducibility', null)).toBe('')
  })

  it('reads a form\'s options as a scale of numbers or short words', () => {
    expect(scaleOptions(['1. STRONG REJECT:  I will argue against it.', '2. I could follow most of it.']).map((o) => [o.value, o.label])).toEqual([
      [1, 'Strong reject'],
      [2, 'I could follow most of it.'],
    ])
    expect(scaleOptions(['No (no computational results)', 'Yes (it has results)']).map((o) => o.value)).toEqual(['No', 'Yes'])
    expect(scaleOptions(['Yes (now)', 'Yes (later)']).map((o) => o.value)).toEqual([1, 2])
  })
})
