import { describe, expect, it } from 'vitest'
import { paperNumbers, unstated } from './stated'

const paperOf = (...texts: string[]) => paperNumbers(texts.map((text, i) => ({ spanId: `s${i}`, text })))

describe('unstated', () => {
  it('names a figure no reading of the paper holds', () => {
    const quote = "BFQ holds search latency to 5.1-6.8 ms (vs. 4.8-9.9 ms with 'none') and 4.4-6.7 ms, respectively"
    const paper = paperOf(quote, 'raising the batch size to 300K')
    expect(unstated('Tripling merge iterations keeps search latency within ~5.7 ms under BFQ.', paper, 's0', quote)).toEqual(['5.7 ms'])
  })

  it('reads the paper as its extraction set it', () => {
    const paper = paperOf('28  558 msg / sec', 'by 2 . 7 -3 . 1 ×', 'to 8.710.6 µ s with DPA', 'blocks of 4 3 , 8 3 and 16 3', 'a share of 0.956')
    const line = 'BrokerA reached 28,558 msg/sec; latency fell 2.7–3.1× to 8.7–10.6 µs for blocks of 16³, 95.6% of the time.'
    expect(unstated(line, paper, 's0', '')).toEqual([])
  })

  it('lets an approximate figure round from its passage, and only from there', () => {
    const span = 'Startup jitter reduced p95 latency from 1.86-1.95 s to 12.2-15.5 ms and peak lag from 9,8989,977 messages to 71-82.'
    const paper = paperOf(span, 'elsewhere it took 1.3 ms')
    expect(unstated('Lag fell from ~9,900 messages and latency from ~1.9 s to ~13 ms, or about 1 ms.', paper, 's0', span)).toEqual(['13 ms', '1 ms'])
  })

  it('takes a sum, a difference or a ratio worked from its own quote', () => {
    const quote = 'API costs of USD $122.66 for GPT and USD $273.90 for the Claude models; 52.0 µs against 18.9 µs'
    const paper = paperOf(quote)
    expect(unstated('Total cost was about $396.56, $151.24 more for Claude, and 2.75× faster.', paper, 's0', quote)).toEqual([])
    expect(unstated('Total cost was $396.66.', paper, 's0', quote)).toEqual(['396.66'])
  })

  it('leaves out what is not a quantity', () => {
    const paper = paperOf('nothing numeric')
    expect(unstated('Section 4.2 and Table 3 run GPT-4 on H100 nodes in 2026 with N=6 layers [12] and 10⁻³ s.', paper, 's0', '')).toEqual([])
  })
})
