import { describe, expect, it } from 'vitest'
import { flagText, isDocument, planItems } from './model'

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
})
