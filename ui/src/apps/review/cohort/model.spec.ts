import { describe, expect, it } from 'vitest'
import { calibrationBars, flagText, isDocument, planItems, rowFlags } from './model'

describe('batch folder and cohort flags', () => {
  it('keeps only documents the server accepts', () => {
    expect(['a.pdf', 'b.MD', 'c.tex', 'd.zip', 'e.docx', 'f.txt', '.hidden/x.pdf'].filter(isDocument)).toEqual(['a.pdf', 'b.MD', 'c.tex', 'd.zip'])
  })

  it('groups a folder of documents one submission per document', () => {
    expect(planItems(['picked/b.pdf', 'picked/a.md', 'picked/notes.txt']).map((i) => i.key)).toEqual(['a', 'b'])
  })

  it('groups packet folders by folder name and names a packet with no main document', () => {
    const out = planItems(['in/p1/p1.pdf', 'in/p1/supp.pdf', 'in/p2/only.md', 'in/p3/x.pdf', 'in/p3/y.pdf'])
    expect(out.map((i) => [i.key, i.document])).toEqual([['p1', 'p1.pdf'], ['p2', 'only.md'], ['p3', null]])
    expect(out[2]!.problem).toMatch(/none is named p3/)
  })

  it('spells out a split in the signal tone and nothing else', () => {
    expect(flagText('split:merit', () => 'Overall merit')).toEqual({ text: 'Split on Overall merit', signal: true })
    expect(flagText('low_evidence', String).signal).toBe(false)
  })

  it('counts a boolean criterion under No and Yes and keeps values off the steps', () => {
    const yes = { criterionId: 'repro', title: 'Reproducibility', min: 0, max: 1, labels: [], kind: 'boolean' }
    expect(calibrationBars(yes, { True: 2, False: 1 }).map((b) => [b.label, b.count])).toEqual([['No', 1], ['Yes', 2]])
    const merit = { criterionId: 'm', title: 'Merit', min: 1, max: 3, labels: [], kind: 'ordinal' }
    expect(calibrationBars(merit, { '2': 1, '2.5': 1 }).map((b) => b.value)).toEqual([1, 2, 3, 2.5])
  })

  it('names every split criterion on one line and keeps other flags apart', () => {
    const t = (id: string) => id.toUpperCase()
    expect(rowFlags(['split:a', 'low_evidence', 'split:b'], ['over_page_limit'], t)).toEqual({
      split: 'Split on A, B',
      others: ['Low evidence: under 90% of quotes verified', 'Over the page limit'],
    })
  })
})
