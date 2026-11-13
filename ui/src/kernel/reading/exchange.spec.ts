import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h } from 'vue'
import { applyEvent, parseEvent, startLive, type LiveExchange } from './exchange'
import ExchangeView from './ExchangeView.vue'
import type { ReaderEvent, ReaderExchange } from './types'

const exchange = (over: Partial<ReaderExchange> = {}): ReaderExchange => ({
  exchange_id: 'x1',
  conversation_id: 'c1',
  seq: 0,
  question: 'What is W?',
  anchor: { span_ids: [], quote: null },
  status: 'answering',
  created_at: '2026-11-12T00:00:00Z',
  ...over,
})

const run = (events: ReaderEvent[]): LiveExchange => events.reduce(applyEvent, startLive('What is W?', { span_ids: [] }))
const delta = (attempt: number, paragraph: number, text: string): ReaderEvent => ({ event: 'delta', exchange_id: 'x1', attempt, paragraph, text })

describe('applyEvent', () => {
  it('builds paragraphs from deltas and drops an earlier attempt after a restart', () => {
    const live = run([
      { event: 'started', exchange: exchange() },
      delta(1, 0, 'W is '),
      delta(1, 0, 'a guess.'),
      { event: 'restart', exchange_id: 'x1', attempt: 2, reason: 'A quote did not match.' },
      delta(1, 1, 'late text from attempt one'),
      delta(2, 0, 'W is the span '),
      delta(2, 1, 'of the run.'),
    ])
    expect(live.draft).toEqual(['W is the span ', 'of the run.'])
    expect(live.restarts).toEqual(['A quote did not match.'])
    expect(live.finished).toBe(false)
  })

  it('treats a delta of a later attempt as a restart and ends on done or error', () => {
    const final = exchange({ status: 'complete' })
    const live = run([delta(1, 0, 'old'), delta(2, 0, 'new'), { event: 'done', exchange: final }, delta(2, 0, ' after')])
    expect(live.draft).toEqual(['new'])
    expect(live.exchange).toBe(final)
    expect(live.finished).toBe(true)

    const failed = run([delta(1, 0, 'x'), { event: 'error', exchange_id: 'x1', detail: 'The reader timed out.' }])
    expect(failed.error).toBe('The reader timed out.')
    expect(failed.finished).toBe(true)
  })

  it('holds the unstated sentence for its attempt only, and ignores kinds it does not know', () => {
    const unstated = (attempt: number, text: string): ReaderEvent => ({ event: 'unstated', exchange_id: 'x1', attempt, text })
    expect(run([unstated(1, 'The source does not say.')]).unstated).toBe('The source does not say.')
    const restarted = { event: 'restart', exchange_id: 'x1', attempt: 2, reason: 'r' } as const
    expect(run([unstated(1, 'The source does not say.'), restarted]).unstated).toBe('')
    expect(run([unstated(1, 'The source does not say.'), delta(2, 0, 'W is')]).unstated).toBe('')
    const late = run([delta(2, 0, 'W is'), unstated(1, 'stale'), unstated(2, 'The supplied passages do not establish this.')])
    expect(late).toMatchObject({ draft: ['W is'], unstated: 'The supplied passages do not establish this.' })
    const unknown = { event: 'someday', exchange_id: 'x1' } as unknown as ReaderEvent
    expect(run([delta(1, 0, 'W is'), unknown])).toMatchObject({ draft: ['W is'], finished: false })
  })
})

describe('ExchangeView while streaming', () => {
  afterEach(() => document.body.replaceChildren())
  const show = (live: LiveExchange) => {
    const host = document.body.appendChild(document.createElement('div'))
    createApp({ render: () => h(ExchangeView, { exchange: null, live, spanInfo: () => null }) }).mount(host)
    return host
  }

  it('shows a stock refusal as the draft answer, and a claim in its place only as draft words', () => {
    const refused = show({ ...startLive('What is W?', { span_ids: [] }), unstated: 'The source does not say.' })
    expect(refused.querySelector('.live .unsaid')?.textContent?.trim()).toBe('The source does not say.')
    expect(refused.querySelector('.unchecked')?.textContent).toContain('Checked when it finishes')

    const partial = show({ ...startLive('Q', { span_ids: [] }), draft: ['W is 3.'], unstated: 'the supplied passages do not establish this' })
    expect(partial.querySelector('.live .unsaid')?.textContent?.trim()).toBe('Partly answered. The supplied passages do not establish this.')

    const claim = show({ ...startLive('Q', { span_ids: [] }), unstated: 'W was never measured.' })
    expect(claim.querySelector('.live .unsaid')).toBeNull()
    expect(claim.querySelector('.draft')?.textContent).toContain('W was never measured.')
  })
})

describe('ExchangeView when done', () => {
  afterEach(() => document.body.replaceChildren())

  it('names a reworded refusal in the coverage line', () => {
    const answer = { coverage: 'not_stated', paragraphs: [], unstated: 'The supplied passages do not establish this.', problems: [], grounded: true, attempts: 1, flags: ['refusal_normalized', 'odd_rewrite'], source_coverage: '3 selected spans' }
    const host = document.body.appendChild(document.createElement('div'))
    createApp({ render: () => h(ExchangeView, { exchange: exchange({ status: 'complete', answer } as Partial<ReaderExchange>), spanInfo: () => null }) }).mount(host)
    expect(host.querySelector('.unsaid')?.textContent?.trim()).toBe('The supplied passages do not establish this.')
    expect(host.querySelector('.coverage')?.textContent).toBe('3 selected spans · refusal reworded to match what the reader saw · odd rewrite')
  })
})

describe('parseEvent', () => {
  it('reads an event and skips frames that are not events', () => {
    expect(parseEvent('{"event":"status","exchange_id":"x","phase":"reading"}')?.event).toBe('status')
    expect(parseEvent('{"text":"no kind"}')).toBeNull()
    expect(parseEvent('not json')).toBeNull()
  })
})
