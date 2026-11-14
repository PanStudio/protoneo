import { describe, expect, it } from 'vitest'
import { captioned, captionOf, printed } from './printed'

describe('printed', () => {
  it('takes words set in capitals down to small capitals, keeping their numerals', () => {
    expect(printed('VI. DISCUSSION: LESSONS LEARNED AND LIMITATIONS')).toEqual({ text: 'VI. Discussion: Lessons learned and limitations', caps: true })
    expect(printed('A. Characterization Insights')).toEqual({ text: 'A. Characterization Insights', caps: false })
    expect(printed('REFERENCES').caps).toBe(true)
    expect(printed('DPA').caps).toBe(true)
    expect(printed('A. EU Placement').caps).toBe(false)
  })
})

describe('captionOf', () => {
  it('drops the label the paper prints at its head, in any of its spellings', () => {
    expect(captionOf({ label: 'Fig. 2', caption: 'Figure 2: (left) Scaled Dot-Product Attention.' })).toEqual({ text: '(left) Scaled Dot-Product Attention.', caps: false })
    expect(captionOf({ label: 'Fig. 1', caption: 'Fig. 1. Operation modes for agents on HPC.' })?.text).toBe('Operation modes for agents on HPC.')
    expect(captionOf({ label: 'Table 1', caption: 'Table 10: Not this one.' })?.text).toBe('Table 10: Not this one.')
    expect(captionOf({ label: 'Table I', caption: 'TABLE I' })).toBeNull()
    expect(captioned({ label: 'Table I', caption: 'TABLE I' })).toBe('Table I')
  })

  it('shows a caption set in capitals in small capitals, and names it as printed', () => {
    const t4 = { label: 'Table IV', caption: 'TABLE IV MODSIM JOB USAGE IN THE HYPOTHESIS LAB. REFUSAL CLASSES ARE THE ENFORCED CLAUSES OF TABLE II.' }
    expect(captionOf(t4)).toEqual({ text: 'Modsim job usage in the hypothesis lab. Refusal classes are the enforced clauses of table II.', caps: true })
    expect(captioned(t4)).toBe('Table IV: MODSIM JOB USAGE IN THE HYPOTHESIS LAB. REFUSAL CLASSES ARE THE ENFORCED CLAUSES OF TABLE II.')
    expect(captionOf({ label: 'Table VII', caption: 'TABLE VII ACADEMY (§IV-B)' })?.text).toBe('Academy (§IV-B)')
  })
})
