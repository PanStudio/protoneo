import { describe, expect, it } from 'vitest'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { ObjectEntry, Span } from '../../../kernel/source/adapters'
import { composeClaims, named, type ClaimInputs, type ClaimsAid } from './claimsMap'
import type { AnalysisNode, DeskCrux, PaperAnalysis } from './layers'

const SOURCE = 'src_a'
const span = (n: number) => `${SOURCE}:${String(n).padStart(5, '0')}`

function node(id: string, type: AnalysisNode['type'], at: number, quote = `quote ${id}`, verified = true): AnalysisNode {
  return {
    node_id: id, type, label: `${type} ${id}`, detail: '', page: 1, section: null, verified,
    citations: [{ span_id: span(at), quote, verification: verified ? 'verified' : 'unverified' }],
  }
}

/** The aid lists claims and contributions with the server's own checks on them. */
function aid(nodes: AnalysisNode[], numbers: Record<string, string[]> = {}): ClaimsAid {
  const claims = nodes
    .filter((n) => n.type === 'claim' || n.type === 'contribution')
    .map((n) => ({
      claim: {
        node_id: n.node_id, type: n.type, label: n.label, detail: n.detail, interpretation: 'unverified' as const,
        citations: n.citations.map((c) => ({ span_id: c.span_id, quote: c.quote, event_id: null, status: c.verification })),
        verification: n.verified ? ('verified' as const) : ('unverified' as const), unsupported_numbers: numbers[n.node_id] ?? [],
      },
      evidence: [],
    }))
  return { source_id: SOURCE, analysis_version: 1, status: 'done', claims, limitations: ['Support links are machine extractions.'], total: claims.length, offset: 0, limit: 100 }
}

function inputs(nodes: AnalysisNode[], edges: [string, string, string][], extra: Partial<ClaimInputs> = {}): ClaimInputs {
  const analysis = { status: 'done', nodes, edges: edges.map(([source, type, target]) => ({ source, type, target })) } as unknown as PaperAnalysis
  return {
    aid: aid(nodes), analysis, order: new Map(Array.from({ length: 20 }, (_, i) => [span(i), i])), pageOf: () => 1,
    objects: [], ledger: [], cruxes: [], sourceId: SOURCE, ...extra,
  }
}

function figure(label: string, at: number, mentions: number[]): ObjectEntry {
  return { kind: 'figure', label, span_id: span(at), caption: '', caption_span_ids: [], mentions: mentions.map(span), page: 3, status: 'described', has_crop: true }
}

function event(eventId: string, at: number, tags: string[], valid: boolean | null = true): LedgerEntry {
  return {
    eventId, seq: 1, turnId: null, speaker: 'p_a', kind: 'claim', criterionId: null, targets: [], addressedTo: [], text: 'said',
    value: null, confidence: null, citations: [{ spanId: span(at), eventId: null, quote: 'q', status: 'verified' }],
    verification: 'verified', tags, valid, createdAt: null,
  }
}

describe('composeClaims', () => {
  it('grades a claim on the results the paper holds, a figure making one enough, and a design on what it produces', () => {
    const nodes = [
      node('two', 'claim', 1), node('r1', 'result', 2), node('r2', 'result', 3),
      node('fig', 'claim', 4), node('r3', 'result', 5),
      node('one', 'claim', 6), node('r4', 'result', 7), node('r5', 'result', 8, 'gone', false),
      node('design', 'contribution', 0), node('r6', 'result', 9), node('r7', 'result', 10),
    ]
    const map = composeClaims(
      inputs(nodes, [['r1', 'supports', 'two'], ['r2', 'supports', 'two'], ['r3', 'supports', 'fig'], ['r4', 'supports', 'one'], ['r5', 'supports', 'one'], ['design', 'produces', 'r6'], ['design', 'produces', 'r7']], {
        objects: [figure('Fig. 6', 15, [5])],
      }),
    )
    const by = Object.fromEntries([...map.contributions, ...map.claims].map((c) => [c.nodeId, c]))
    expect(by.two).toMatchObject({ support: 'held', why: '2 results.' })
    expect(by.fig).toMatchObject({ support: 'held', why: '1 result, shown in Fig. 6.' })
    // A result whose quote the paper does not hold is listed after, and does not count.
    expect(by.one).toMatchObject({ support: 'thin', why: 'One result, in no figure or table.' })
    expect(by.one!.backing.map((b) => [b.nodeId, b.held])).toEqual([['r4', true], ['r5', false]])
    expect(by.design).toMatchObject({ support: 'held' })
    expect(map.claims.map((c) => c.nodeId)).toEqual(['two', 'fig', 'one'])
    expect(map.counts).toEqual({ held: 3, thin: 1, open: 0 })
  })

  it('says plainly when nothing stands behind a claim, or only another claim does, or its own quote fails', () => {
    const nodes = [node('bare', 'claim', 1), node('leaning', 'claim', 2), node('base', 'claim', 3), node('r', 'result', 4), node('false', 'claim', 5, 'x', false)]
    const map = composeClaims(inputs(nodes, [['base', 'supports', 'leaning']]))
    const by = Object.fromEntries(map.claims.map((c) => [c.nodeId, c]))
    expect(by.bare).toMatchObject({ support: 'open', why: 'No result was found behind it.' })
    expect(by.leaning).toMatchObject({ support: 'thin', why: 'Only another claim stands behind it, no result.' })
    expect(by.false).toMatchObject({ support: 'open', why: 'The paper does not hold its own quote.' })

    // A design or an artifact the paper describes in its own words is thin with no result, not unsupported.
    const designs = composeClaims(inputs([node('harness', 'contribution', 6), node('lost', 'contribution', 7, 'x', false)], [])).contributions
    expect(designs.map((c) => [c.nodeId, c.support, c.why])).toEqual([
      ['harness', 'thin', 'The paper describes it, but no result was linked to it.'],
      ['lost', 'open', 'The paper does not hold its own quote.'],
    ])

    // Results behind the claim it leans on count, and say whose they are.
    const through = composeClaims(inputs(nodes, [['base', 'supports', 'leaning'], ['r', 'supports', 'base']])).claims.find((c) => c.nodeId === 'leaning')!
    expect(through.backing).toMatchObject([{ nodeId: 'r', via: 'claim base' }])
  })

  it('backs a design linked forward by the results behind the claims it makes, and by its method of the same name', () => {
    const nodes = [
      node('mha', 'contribution', 0), node('subspaces', 'claim', 1), node('ablation', 'result', 2),
      node('guard', 'contribution', 3), node('m', 'method', 4), node('conform', 'result', 5), node('lone', 'contribution', 6), node('says', 'claim', 7),
    ]
    nodes[4]!.label = 'Contribution: guard!'
    const map = composeClaims(inputs(nodes, [['mha', 'supports', 'subspaces'], ['ablation', 'supports', 'subspaces'], ['m', 'produces', 'conform'], ['lone', 'supports', 'says']]))
    const by = Object.fromEntries(map.contributions.map((c) => [c.nodeId, c]))
    expect(by.mha!.backing).toMatchObject([{ nodeId: 'ablation', via: 'claim subspaces' }])
    expect(by.guard!.backing).toMatchObject([{ nodeId: 'conform', via: null }])
    expect(by.lone).toMatchObject({ support: 'thin', why: 'Only another claim stands behind it, no result.' })
    // The claim a design makes is not backed by the design's own results in turn.
    expect(map.claims.find((c) => c.nodeId === 'subspaces')!.backing.map((b) => b.nodeId)).toEqual(['ablation'])
  })

  it("finds a limitation linked either way, and one on a design's method of the same name", () => {
    const nodes = [node('k', 'claim', 0), node('l1', 'limitation', 1), node('l2', 'limitation', 2), node('d', 'contribution', 3), node('m', 'method', 4), node('l3', 'limitation', 5)]
    nodes[4]!.label = 'contribution d'
    const map = composeClaims(inputs(nodes, [['k', 'limits', 'l1'], ['l2', 'limits', 'k'], ['l3', 'limits', 'm']]))
    expect(map.claims[0]!.limits.map((l) => l.nodeId)).toEqual(['l1', 'l2'])
    expect(map.contributions[0]!.limits.map((l) => l.nodeId)).toEqual(['l3'])
  })

  it('names the section a claim and its results sit in by the outline, over the analysis', () => {
    const nodes = [{ ...node('c', 'claim', 1), section: 'environment.' }, { ...node('r', 'result', 2), section: 'Output:' }]
    const sectionOf = (id: string) => (id === span(1) ? 'I. INTRODUCTION' : null)
    const [claim] = composeClaims(inputs(nodes, [['r', 'supports', 'c']], { sectionOf })).claims
    expect(claim!.section).toBe('I. INTRODUCTION')
    expect(claim!.backing[0]!.section).toBeNull()
    expect(composeClaims(inputs(nodes, [['r', 'supports', 'c']])).claims[0]!.section).toBe('environment.')
  })

  it('counts a number as held when a quote behind the claim has it, in any spelling', () => {
    const nodes = [node('k', 'claim', 1), node('r', 'result', 2, 'reduced post time from 8 . 70 to 1,024 μ s')]
    const input = inputs(nodes, [['r', 'supports', 'k']])
    input.aid = aid(nodes, { k: ['8.7', '1024 μs', '98%'] })
    const [k] = composeClaims(input).claims
    expect(k).toMatchObject({ missing: ['98%'], support: 'thin', why: '98% is in no quote behind it.' })
  })

  it('takes a number rounded from one behind it, or a factor the paper spells out, as held, but not across units', () => {
    const nodes = [
      node('k', 'claim', 1, 'escalated after 7.27 and 10.45 s, a 55.1% reduction'),
      node('r', 'result', 2, 'falls 20.02% under mixed load, lasting 4.7 ms; reduced by a factor of four to eleven on three nodes'),
    ]
    const input = inputs(nodes, [['r', 'supports', 'k']])
    input.aid = aid(nodes, { k: ['7.3', '10.5 s', '55%', '20%', '11×', '5 s', '3×', '10.3 s'] })
    const [k] = composeClaims(input).claims
    expect(k).toMatchObject({ missing: ['5 s', '3×', '10.3 s'], why: '5 s, 3× and 10.3 s are in no quote behind it.' })
  })

  it('finds a result the analysis left unlinked by the quantity and subject it shares with the claim', () => {
    const nodes = [
      node('k', 'claim', 1, 'scheduling lowers kernel latency by up to 3 × .'), node('same', 'result', 2, 'achieves 3 × lower latency'),
      node('other', 'result', 3, 'is 3 × faster'), node('near', 'result', 4, 'achieves 3 . 4 × lower latency'),
    ]
    nodes[0]!.label = 'Spread scheduling lowers kernel latency up to 3×'
    nodes[1]!.label = 'Spread scheduling cuts latency 3×'
    nodes[2]!.label = 'Allgather is 3× faster'
    nodes[3]!.label = 'Kernel latency 3.4× lower'
    const [k] = composeClaims(inputs(nodes, [])).claims
    expect(k!.backing.map((b) => [b.nodeId, b.match])).toEqual([['same', '3×']])
    expect(k).toMatchObject({ support: 'thin', why: 'One result, in no figure or table.' })
  })

  it('points a claim with no result to the later passage that states its own number on its subject', () => {
    const nodes = [node('k', 'claim', 1, 'Memory Aperture load/store latency is about 600 ns.')]
    nodes[0]!.label = 'Memory Aperture load/store latency ~600 ns'
    const passage = (n: number, page: number, text: string): Span => ({ spanId: span(n), seq: n, kind: 'paragraph', text, locator: { page } as Span['locator'] })
    const spans = [
      passage(1, 1, 'Memory Aperture load/store latency is about 600 ns.'),
      passage(2, 1, 'Methods over the Memory Aperture reach 600 ns latency, we find.'),
      passage(3, 3, 'Fig. 2 presents the measured latency. The Memory Aperture methods achieve a latency of 600 ns for small payloads. RDMA is slower.'),
      passage(4, 4, 'A DPA thread wakes in 600 ns on its own.'),
    ]
    const [k] = composeClaims(inputs(nodes, [], { spans })).claims
    expect(k!.echo).toMatchObject({ spanId: span(3), page: 3, quantity: '600ns', quote: 'The Memory Aperture methods achieve a latency of 600 ns for small payloads.' })
    // Said again in the results, the number is something behind the claim: thin, not unsupported.
    expect(k).toMatchObject({ support: 'thin', why: 'No result was found behind it. Its 600 ns recurs on p. 3.' })

    // A number stated again on another subject is not an echo.
    const alone = composeClaims(inputs(nodes, [], { spans: [spans[0]!, spans[3]!] })).claims[0]!
    expect(alone).toMatchObject({ echo: null, support: 'open' })
  })

  it('shows a result in the figure the passage before it introduces, not one it only points to or another section has', () => {
    const passage = (n: number, text: string): Span => ({ spanId: span(n), seq: n, kind: 'paragraph', text, locator: { page: 3 } as Span['locator'] })
    const spans = [
      passage(1, 'We vary the policy. Fig. 4 compares the three policies.'), passage(2, 'Spread cuts latency 3×.'),
      passage(3, 'As shown in Table VI, the skill ports.'), passage(4, 'All 172 actions were traced.'),
      passage(5, 'The top panel of Fig. 8 reports tail latency.'), passage(6, 'Latency holds from 1 to 8 nodes.'),
    ]
    const nodes = [node('k', 'claim', 0), node('r4', 'result', 2), node('r6', 'result', 4), node('r8', 'result', 6)]
    const objects = [figure('Fig. 4', 10, [1]), { ...figure('Table VI', 11, [3]), kind: 'table' as const }, figure('Fig. 8', 12, [5])]
    const edges: [string, string, string][] = [['r4', 'supports', 'k'], ['r6', 'supports', 'k'], ['r8', 'supports', 'k']]
    const shown = (extra: Partial<ClaimInputs>) =>
      Object.fromEntries(composeClaims(inputs(nodes, edges, { spans, objects, ...extra })).claims[0]!.backing.map((b) => [b.nodeId, b.shown.map((s) => s.label)]))
    expect(shown({})).toEqual({ r4: ['Fig. 4'], r6: [], r8: ['Fig. 8'] })
    expect(shown({ sectionOf: (id) => (id === span(5) ? 'II' : 'III') })).toMatchObject({ r8: [] })
  })

  it('brings in what the panel said of the claim or its results, and the cruxes there, leaving withdrawn words out', () => {
    const nodes = [node('k', 'claim', 1), node('r', 'result', 2)]
    const cruxes = [{ id: 'x', text: 'Is it real?', criterionId: null, events: ['e9'], spanIds: [span(2)] }, { id: 'y', text: 'Elsewhere', criterionId: null, events: [], spanIds: [span(9)] }] as DeskCrux[]
    const ledger = [event('e1', 1, ['strength']), event('e2', 2, ['weakness']), event('e3', 2, [], false), event('e4', 9, ['weakness'])]
    const [k] = composeClaims(inputs(nodes, [['r', 'supports', 'k']], { ledger, cruxes })).claims
    expect(k!.said.map((s) => [s.event.eventId, s.stance])).toEqual([['e1', 'strength'], ['e2', 'weakness']])
    expect(k!.cruxes.map((c) => c.id)).toEqual(['x'])
  })
})

describe('named', () => {
  it('names labels of one kind together, as a reader would', () => {
    expect(named(['Fig. 4', 'Fig. 6'])).toBe('Figs. 4 and 6')
    expect(named(['Table VII', 'Fig. 3'])).toBe('Table VII and Fig. 3')
    expect(named(['Fig. 4', 'Table II', 'Fig. 6'])).toBe('Figs. 4 and 6, Table II')
    expect(named(['Table I', 'Table II', 'Table III'])).toBe('Tables I, II and III')
    expect(named(['Fig. 2'])).toBe('Fig. 2')
  })

  it('lists the numbers of one kind in the order the paper sets them', () => {
    expect(named(['Fig. 4', 'Fig. 2'])).toBe('Figs. 2 and 4')
    expect(named(['Table IX', 'Table IV', 'Table VI'])).toBe('Tables IV, VI and IX')
    expect(named(['Fig. 10', 'Fig. 9b'])).toBe('Figs. 9b and 10')
  })

  it('says an object the paper did not number as a reader would, by its page', () => {
    expect(named(['Table on page 6'])).toBe('a table on p. 6')
    expect(named(['Fig. 2', 'Table on page 6'])).toBe('Fig. 2 and a table on p. 6')
    expect(named(['Table on page 6', 'Table on page 9'])).toBe('a table on p. 6 and a table on p. 9')
  })
})
