import { describe, expect, it } from 'vitest'
import { applyEvent, parseEvent, startLive, type LiveExchange } from './exchange'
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
})

describe('parseEvent', () => {
  it('reads an event and skips frames that are not events', () => {
    expect(parseEvent('{"event":"status","exchange_id":"x","phase":"reading"}')?.event).toBe('status')
    expect(parseEvent('{"text":"no kind"}')).toBeNull()
    expect(parseEvent('not json')).toBeNull()
  })
})
