import { describe, expect, it } from 'vitest'
import { blockers, isOverride, missingFromErrors, toPreview } from './model'

const preview = toPreview({
  blocks: [{ submission: 'syn001', title: 'A' }, { submission: 'syn002', title: 'B' }],
  submission: null,
  fields: [
    { field_id: 'merit', question: 'Overall Merit', kind: 'choice', required: true, options: ['1', '2'], source: 'criterion', value: '2', origin: 'human' },
    { field_id: 'expertise', question: 'Reviewer Expertise', kind: 'choice', required: true, options: ['1', '2'], source: 'human', value: null, origin: null },
  ],
  missing: ['expertise'],
})

describe('venue form export', () => {
  it('blocks the download until a block is picked and every required answer exists', () => {
    expect(blockers(preview, null)).toEqual(['Pick the submission this review fills.', 'Answer the required question: Reviewer Expertise.'])
    expect(blockers({ ...preview, missing: [] }, 'syn001')).toEqual([])
    expect(blockers(null, null)).toHaveLength(1)
  })

  it('marks a machine field the person answered as an override', () => {
    expect(isOverride(preview.fields[0]!)).toBe(true)
    expect(isOverride(preview.fields[1]!)).toBe(false)
  })

  it('reads the missing field ids from a 422', () => {
    expect(missingFromErrors(['answers.expertise: required answer missing', 'submission: x'])).toEqual(['expertise'])
  })
})
