import { describe, expect, it } from 'vitest'
import { composeBrief, numberRuns, retitledAs, titleSpanOf } from './brief'
import type { AnalysisNode, PaperAnalysis } from './layers'

function node(id: string, type: AnalysisNode['type'], label: string, span: string, verified = true): AnalysisNode {
  return {
    node_id: id,
    type,
    label,
    detail: '',
    citations: [{ span_id: span, quote: `q ${id}`, verification: verified ? 'verified' : 'unverified' }],
    verified,
    page: 1,
    section: null,
  }
}

function analysis(nodes: AnalysisNode[], edges: PaperAnalysis['edges'] = []): PaperAnalysis {
  return { status: 'done', nodes, edges } as unknown as PaperAnalysis
}

const order = new Map(['s1', 's2', 's3', 's4', 's5', 's6', 's7', 's8'].map((s, i) => [s, i]))

describe('composeBrief', () => {
  it('leaves out and counts what the paper does not hold, keeping paper order', () => {
    const b = composeBrief(
      analysis([node('c2', 'contribution', 'Later', 's5'), node('c1', 'contribution', 'Earlier', 's2'), node('c3', 'contribution', 'Unheld', 's3', false)]),
      order,
    )!
    expect(b.dropped).toBe(1)
    expect(b.sections.map((s) => s.id)).toEqual(['claims'])
    expect(b.sections[0]!.lead.map((l) => l.head)).toEqual(['Earlier', 'Later'])
  })

  it('leads with results that back a claim and carry numbers, naming what they beat', () => {
    const nodes = [
      node('m', 'method', 'Direct access', 's1'),
      node('b', 'baseline', 'OpenMPI (host-driven)', 's1'),
      node('k', 'claim', 'Faster', 's1'),
      ...['s2', 's3', 's4', 's5', 's6'].map((s, i) => node(`plain${i}`, 'result', `Plain ${i}`, s)),
      node('r', 'result', 'Latency drops 3.4×', 's8'),
      node('r2', 'result', 'Beats OpenMPI by 2×', 's7'),
    ]
    const b = composeBrief(
      analysis(nodes, [
        { source: 'r', target: 'k', type: 'supports' },
        { source: 'm', target: 'r', type: 'produces' },
        { source: 'm', target: 'r2', type: 'produces' },
        { source: 'm', target: 'b', type: 'compared_to' },
      ]),
      order,
    )!
    const found = b.sections.find((s) => s.id === 'results')!
    expect(found.lead.slice(-2)).toMatchObject([{ nodeId: 'r2', versus: null }, { nodeId: 'r', versus: 'OpenMPI' }])
    expect(found.lead).toHaveLength(5)
    expect(found.more).toHaveLength(2)
  })

  it("names the baseline a result is compared with itself before its method's", () => {
    const nodes = [node('m', 'method', 'Direct access', 's1'), node('b', 'baseline', 'OpenMPI', 's1'), node('b2', 'baseline', 'MPICH', 's1'), node('r', 'result', 'Fewer stalls', 's2')]
    const edges: PaperAnalysis['edges'] = [
      { source: 'm', target: 'r', type: 'produces' },
      { source: 'm', target: 'b', type: 'compared_to' },
      { source: 'r', target: 'b2', type: 'compared_to' },
    ]
    expect(composeBrief(analysis(nodes, edges), order)!.sections.find((s) => s.id === 'results')!.lead[0]).toMatchObject({ versus: 'MPICH' })
  })

  it('says a method once when the paper also claims it as a contribution', () => {
    const b = composeBrief(
      analysis([node('c', 'contribution', 'Double-shared Aperture-backed memory', 's1'), node('m', 'method', 'Double-shared aperture-backed memory regions', 's4'), node('n', 'method', 'Persistent threads', 's5')]),
      order,
    )!
    expect(b.sections.find((s) => s.id === 'method')!.lead.map((l) => l.nodeId)).toEqual(['n'])
    expect(b.dropped).toBe(0)
  })

  it('is nothing until the analysis is done', () => {
    expect(composeBrief(null, order)).toBeNull()
    expect(composeBrief({ ...analysis([node('c', 'contribution', 'x', 's1')]), status: 'running' } as PaperAnalysis, order)).toBeNull()
  })
})

describe('numberRuns', () => {
  it('sets figures with their units apart from words', () => {
    expect(numberRuns('drops 18.9–21.8 µs, or 3.4× at 98%').filter((r) => r.number).map((r) => r.text)).toEqual(['18.9–21.8 µs', '3.4×', '98%'])
  })
})

describe('retitledAs', () => {
  const pdf = 'Offloading Reduction Trees to Smart Switches for Small-Message Collectives'

  it('gives the PDF title when the paper was submitted under another', () => {
    expect(retitledAs('Fast Small-Message Collectives with Programmable Switches', pdf)).toBe(pdf)
  })

  it('takes a reworded or recased title, a file name or a missing one as the same', () => {
    expect(retitledAs('A Look inside Disk-based Streaming Tensor Cache: A Study', 'A Look Inside Disk-Based Streaming Tensor Caches: A Study')).toBeNull()
    expect(retitledAs('Some Title of a Paper', 'sub08.pdf')).toBeNull()
    expect(retitledAs('Some Title of a Paper', null)).toBeNull()
  })

  it('finds where the first page prints the title', () => {
    const at = (text: string, page: number) => ({ text, locator: { page } })
    const spans = [at('Abstract: offloading reduction trees to', 2), at('Offloading Reduction Trees to Smart Switches for', 1)]
    expect(titleSpanOf(spans, pdf)).toBe(spans[1])
  })
})
