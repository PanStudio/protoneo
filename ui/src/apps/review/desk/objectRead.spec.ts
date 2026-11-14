import { describe, expect, it } from 'vitest'
import type { ObjectEntry, Span } from '../../../kernel/source/adapters'
import { readObject, readTable, type Num } from './objectRead'

const span = (spanId: string, text: string, page = 8) => ({ spanId, text, locator: { page } }) as Span
const object = (over: Partial<ObjectEntry>) =>
  ({ kind: 'table', span_id: 't', number: '2', label: 'Table 2', caption_span_ids: ['cap'], caption: '', mentions: [], page: 8, status: 'parsed', has_crop: true, ...over }) as ObjectEntry
const spans = (...list: Span[]) => new Map(list.map((s) => [s.spanId, s]))
const nums = (r: ReturnType<typeof readObject>) => r.mentions.flatMap((m) => m.pieces.filter((p): p is Num => typeof p !== 'string'))

const TABLE_2 = `| Model | BLEU | BLEU | Training Cost (FLOPs) | Training Cost (FLOPs) |
|---|---|---|---|---|
| | EN-DE | EN-FR | EN-DE | EN-FR |
| ByteNet [18] | 23.75 | | | |
| MoE [32] | 26.03 | 40.56 | 2 . 0 · 10 19 | 1 . 2 · 10 20 |
| GNMT + RL Ensemble [38] | 26.30 | 41.16 | 1 . 8 · 10 20 | 1 . 1 · 10 21 |
| ConvS2S Ensemble [9] | 26.36 | 41.29 | 7 . 7 · 10 19 | 1 . 2 · 10 21 |
| Transformer (big) | 28.4 | 41.8 | 2 . 3 · 10 19 | 2 . 3 · 10 19 |`

describe('readTable', () => {
  it('joins a two-line head and reads the PDF’s spaced numbers whole', () => {
    const t = readTable(TABLE_2)!
    expect(t.head).toEqual(['Model', 'BLEU EN-DE', 'BLEU EN-FR', 'Training Cost (FLOPs) EN-DE', 'Training Cost (FLOPs) EN-FR'])
    expect(t.rows[1]![3]).toBe('2.0 · 10 19')
    expect(t.numeric).toBe(true)
  })

  it('keeps a table that starts on data headless, and a table of words is not numeric', () => {
    const t = readTable('| Threads / posts | 13 / 122 |\n|---|---|\n| Posts with evidence | 70 (57%) |')!
    expect(t.head).toEqual(['', ''])
    expect(t.rows).toHaveLength(2)
    expect(readTable('| Clause | Class |\n|---|---|\n| P3 Facility | enforced |\n| P4 Gates | advisory |')!.numeric).toBe(false)
  })

  it('closes up the spaces the PDF puts inside brackets and around an equals sign', () => {
    const t = readTable('| Referee confidence (mean / max, n =38 ) | 0.46 / 0.72 |\n|---|---|\n| Turn failures ( BLOCKED ) | 6 [ 2 ] |')!
    expect(t.rows.map((r) => r.join(' · '))).toEqual(['Referee confidence (mean / max, n = 38) · 0.46 / 0.72', 'Turn failures (BLOCKED) · 6 [2]'])
  })
})

describe('readObject', () => {
  const text =
    'On the WMT 2014 English-to-German translation task, the big transformer model (Transformer (big) in Table 2) outperforms the best previously reported models by more than 2 . 0 BLEU, establishing a new state-of-the-art BLEU score of 28 . 4 . The configuration of this model is listed in the bottom line of Table 3. Training took 3 . 5 days on 8 P100 GPUs.'

  it('finds a quoted number in its cell, works one out, and flags one in no cell', () => {
    const o = object({ mentions: ['m1', 'm2'] })
    const r = readObject(o, spans(span('t', TABLE_2), span('m1', text), span('m2', 'Table 2 shows 40.4 BLEU on EN-FR [9].')))
    expect(r.mentions).toHaveLength(2)
    const [worked, quoted, absent] = nums(r)
    expect(quoted).toMatchObject({ value: '28.4', check: 'in', mark: 1, cells: [{ where: 'Transformer (big) · BLEU EN-DE' }] })
    // 2.0 is a tenth: 28.4 − 26.36 is it; 28.4 − 26.30 and 28.4 − 26.03 are not.
    expect(worked).toMatchObject({ text: '2.0', check: 'worked', from: '28.4 − 26.36' })
    expect(absent).toMatchObject({ value: '40.4', check: 'absent' })
    // The year, the table's own number, the citation and Table 3's sentence are not read.
    expect(nums(r).map((n) => n.value)).toEqual(['2', '28.4', '40.4'])
    expect(r.summary).toBe('The text quotes 1 number from it. 1 number is worked out from its cells. 1 number cited with it is in no cell.')
  })

  it('says when the text quotes every number from the table', () => {
    const t = '| Threads / posts / hypotheses | 13 / 122 / 38 |\n|---|---|\n| Posts carrying evidence | 70 (57%) |\n| bundles / reports | 65 / 5 |'
    const m = 'As shown in Table IV, across 13 threads, 122 posts, and 38 adjudicated hypotheses, 57% of posts carry the evidence they rest on: 65 citation bundles and 5 simulation test reports.'
    const r = readObject(object({ number: 'IV', label: 'Table IV', mentions: ['m'] }), spans(span('t', t), span('m', m)))
    expect(r.quoted.map((n) => n.value)).toEqual(['13', '122', '38', '57', '65'])
    expect(r.summary).toBe('The text quotes 5 numbers from it, each one in the table.')
  })

  it('does not flag a count of the setup, and still finds one a cell holds', () => {
    const t = '| Gate | Runs | Mean (ms) |\n|---|---|---|\n| MCP layer | 256 | 1.0 |\n| Fast tier | 128 | 0.3 |'
    const m = 'Table VIII reports overheads from canned campaigns (100-256 runs) on 32 nodes; the layer adds 1.4 ms.'
    const r = readObject(object({ number: 'VIII', label: 'Table VIII', mentions: ['m'] }), spans(span('t', t), span('m', m)))
    expect(nums(r).map((n) => [n.value, n.check])).toEqual([['256', 'in'], ['1.4', 'absent']])
  })

  it('reads a figure against its description and flags nothing', () => {
    const fig = span('f', '[Figure description] A bar chart of throughput for 1 to 32 concurrent campaigns; p95 latency stays under 4 ms.')
    const m = span('m', 'The generator sustains at least 32 concurrent campaigns, and tool-call success is 100% across the replay (Fig. 9).')
    const r = readObject(object({ kind: 'figure', number: '9', label: 'Fig. 9', span_id: 'f', status: 'described', mentions: ['m'] }), spans(fig, m))
    expect(r.table).toBeNull()
    expect(nums(r).map((n) => [n.value, n.check])).toEqual([['32', 'described'], ['100', 'unread']])
    expect(r.absent).toEqual([])
    expect(r.summary).toBe('The text reads 2 numbers off it; its description shows 1 of them.')
    const one = readObject(object({ kind: 'figure', number: '8', label: 'Fig. 8', span_id: 'f', status: 'described', mentions: ['m'] }), spans(fig, span('m', 'Enabling all gates shifts wall time by about 2% (Fig. 8).')))
    expect(one.summary).toBe('The text reads 1 number off it; its description does not show it.')
  })

  it('takes a cell held to more places as the number rounded, and never flags a bound', () => {
    const t = '| Mode | p50 | p99 |\n|---|---|---|\n| BASE | 22.404 | 27.916 |\n| INVESTIGATION | 23.915 | 28.251 |'
    const m = 'The window stayed below 29 ms at p99 in both modes, about 24 ms at p50, and 28.3 ms at worst (Table II). It never exceeded 31.5 ms (Table II).'
    const r = readObject(object({ number: 'II', label: 'Table II', mentions: ['m'] }), spans(span('t', t), span('m', m)))
    expect(nums(r).map((n) => [n.value, n.check, n.cells.map((c) => c.where)])).toEqual([
      ['24', 'in', ['INVESTIGATION · p50']],
      ['28.3', 'in', ['INVESTIGATION · p99']],
    ])
    expect(r.absent).toEqual([])
  })

  it('reads a row’s own name, and the end of a number at a comma', () => {
    const t = '| Cadence | Mode | Detected/30 |\n|---|---|---|\n| 500 ms | BASE | 30 |\n| 1 s | BASE | 28 |\n| 5 s | BASE | 62 |'
    const m = 'At 500 ms, the detector caught all 30 events; fixed 5 s detected 62, missing 41 (Table III).'
    const r = readObject(object({ number: 'III', label: 'Table III', mentions: ['m'] }), spans(span('t', t), span('m', m)))
    expect(nums(r).map((n) => [n.text, n.check])).toEqual([['500', 'in'], ['30', 'in'], ['62', 'in'], ['41', 'absent']])
  })

  it('does not flag what a sentence pointing to other tables too may be giving from them', () => {
    const t = '| Gap | Broker | TP |\n|---|---|---|\n| 45 s | BrokerA | 6,923 |\n| 15 s | BrokerA | 6,987 |\n| 15 s | BrokerB | 1,720 |'
    const m = "This trial is excluded for the 15-second-gap condition (Table V reflects n = 19 of the 20 trials, and Table VI's cell reflects n = 17); it is retained in Table II at 6 , 987 msg/s."
    const r = readObject(object({ number: 'II', label: 'Table II', mentions: ['m'] }), spans(span('t', t), span('m', m)))
    expect(nums(r).map((n) => [n.value, n.check])).toEqual([['15', 'in'], ['6987', 'in']])
  })

  it('works out a percentage from a cell’s spread, or from two numbers the sentence gives', () => {
    const t = '| Conc. | TP producer |\n|---|---|\n| 1 | 24 , 846 ± 6 , 783 |\n| 5 | 29 , 549 ± 662 |\n| 50 | 28 , 836 ± 1 , 852 |'
    const m = 'The outlier in Table III is concurrency 1, whose coefficient of variation was 27.3% against 2.2 -6.4% at all other levels.'
    const r = readObject(object({ number: 'III', label: 'Table III', mentions: ['m'] }), spans(span('t', t), span('m', m)))
    expect(nums(r).map((n) => [n.value, n.check, n.from])).toEqual([
      ['27.3', 'worked', '6,783 ÷ 24,846'],
      ['2.2', 'worked', '662 ÷ 29,549'],
      ['6.4', 'worked', '1,852 ÷ 28,836'],
    ])
    const t3 = '| Workload | Mean | Min thr |\n|---|---|---|\n| B one-shot | 1054 | 492.65 |\n| D ramp-up | 1012 | 785.32 |'
    const fall = 'During the spikes throughput falls by up to 53% (to 492.65 from a mean of 1054 queries/s; Table III).'
    const r3 = readObject(object({ number: 'III', label: 'Table III', mentions: ['m'] }), spans(span('t', t3), span('m', fall)))
    expect(r3.worked).toMatchObject([{ value: '53', from: '(1054 − 492.65) ÷ 1054' }])
    expect(r3.absent).toEqual([])
  })

  it('works out a total of a row under one head, and leaves a share it cannot place unflagged', () => {
    const t = [
      '| Condition | Policy | Detected/18 | Detected/18 | Detected/18 | Detected/18 | Agent CPU ms/s |',
      '|---|---|---|---|---|---|---|',
      '| In-job | Fixed 5 s | 8 | 18 | 18 | 18 | 17.3 [17.0, 17.5] |',
      '| In-job | Fixed 500 ms | 18 | 18 | 18 | 18 | 62.6 [59.2, 63.9] |',
      '| In-job | Adaptive | 18 | 18 | 18 | 18 | 39.2 [38.2, 39.8] |',
    ].join('\n')
    const m = 'Adaptation detected all 72 while they ran, as did fixed 500 ms sampling, at 62% of its agent CPU; fixed 5 s detected 62, missing 10 (Table VIII).'
    const r = readObject(object({ number: 'VIII', label: 'Table VIII', mentions: ['m'] }), spans(span('t', t), span('m', m)))
    expect(r.worked.map((n) => [n.value, n.from])).toEqual([
      ['72', '18 + 18 + 18 + 18'],
      ['62', '8 + 18 + 18 + 18'],
      ['10', '72 − 62'],
    ])
    expect(r.absent).toEqual([])
  })

  it('leaves a set of numbers no cell holds, said beside ones the table holds, as another measure', () => {
    const t = '| Wkld. | Sched. | Mean/Peak |\n|---|---|---|\n| Opt.-E | none | 5.4/6.7 |\n| Opt.-E | BFQ | 6.4/12.5 |\n| NAND-E | none | 6.5/10.1 |'
    const m =
      'Search latency rises to 12.5 ms/6.4 ms from 6.7 ms/5.4 ms with none, due to higher I/O latency (7.5 ms/1.7 ms vs. 1.9 ms/0.8 ms; Table IV).'
    const r = readObject(object({ number: 'IV', label: 'Table IV', mentions: ['m'] }), spans(span('t', t), span('m', m)))
    expect(r.quoted.map((n) => n.value)).toEqual(['12.5', '6.4', '6.7', '5.4'])
    expect(r.absent).toEqual([])
    // One number off among numbers the table holds is still flagged.
    const typo = 'Search latency rises to 12.6 ms/6.4 ms (Table IV).'
    const r2 = readObject(object({ number: 'IV', label: 'Table IV', mentions: ['m'] }), spans(span('t', t), span('m', typo)))
    expect(r2.absent.map((n) => n.value)).toEqual(['12.6'])
  })

  it('says plainly when nothing points to it', () => {
    expect(readObject(object({ kind: 'figure', label: 'Fig. 3' }), spans()).summary).toBe('No passage of the text points to it.')
  })
})
