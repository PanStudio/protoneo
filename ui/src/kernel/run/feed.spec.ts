import { describe, expect, it } from 'vitest'
import { OFF_ROUTE, toTurnRow } from './adapters'
import { applyFrame, createFeed, mergeTurnRows, normalizeFrame, settled, timeline, type FeedEvent, type TimelineStep } from './feed'
import { phaseName, phaseNowOf, phasesAhead } from './speaking'

describe('normalizeFrame', () => {
  it('reads the server envelope, flat events and token frames', () => {
    expect(normalizeFrame({ type: 'event', seq: 3, event_type: 'run_started', data: { a: 1 }, created_at: 'x' })).toEqual({
      seq: 3,
      type: 'run_started',
      data: { a: 1 },
      createdAt: 'x',
    })
    expect(normalizeFrame({ seq: 4, type: 'step_completed', status: 'ok', step_index: 0 })).toEqual({
      seq: 4,
      type: 'step_completed',
      data: { status: 'ok', step_index: 0 },
      createdAt: null,
    })
    expect(normalizeFrame({ type: 'token', turn_id: 't1', text: 'hi' })).toEqual({ type: 'token', turnId: 't1', text: 'hi' })
    expect(normalizeFrame({ type: 'token', text: 'orphan' })).toBeNull()
    expect(normalizeFrame({ type: 'event' })).toBeNull()
  })
})

describe('timeline', () => {
  const ev = (seq: number, type: string, data: Record<string, unknown>): FeedEvent => ({ seq, type, data, createdAt: null })

  it('shows a turn held by the node gate until it is admitted, and never reopens a finished turn', () => {
    const feed = createFeed()
    applyFrame(feed, ev(1, 'turn_started', { turn_id: 'tg', participant_id: 'p_a', kind: 'assess', step_index: 0 }))
    applyFrame(feed, ev(2, 'turn_waiting', { turn_id: 'tg', node: 'gpu', model: 'gemma-4', waiting: true }))
    expect(feed.turns.tg!.waitingFor).toBe('gpu to load gemma-4')
    applyFrame(feed, ev(3, 'turn_waiting', { turn_id: 'tg', node: 'gpu', model: 'gemma-4', waiting: false }))
    expect(feed.turns.tg!.waitingFor).toBeNull()
    applyFrame(feed, ev(4, 'turn_accepted', { turn_id: 'tg', status: 'accepted' }))
    applyFrame(feed, ev(5, 'turn_waiting', { turn_id: 'tg', node: 'gpu', model: 'gemma-4', waiting: true }))
    expect(feed.turns.tg!.waitingFor).toBeNull()
  })

  it('orders steps and keeps scheduled turn order, with REST fields merged in', () => {
    const feed = createFeed()
    applyFrame(feed, ev(1, 'step_started', { step_index: 0, protocol_path: 'sequence/0:independent', turn_ids: ['tb', 'ta'] }))
    applyFrame(feed, ev(2, 'turn_started', { turn_id: 'ta', participant_id: 'p_a', kind: 'assess', step_index: 0 }))
    applyFrame(feed, ev(3, 'turn_accepted', { turn_id: 'ta', status: 'accepted', attempts: 1, violations: [] }))
    applyFrame(feed, ev(4, 'step_completed', { step_index: 0, status: 'completed' }))
    applyFrame(feed, ev(5, 'step_started', { step_index: 1, protocol_path: 'sequence/1:debate', turn_ids: ['tc'] }))
    mergeTurnRows(feed, [
      toTurnRow({ turn_id: 'ta', step_index: 0, status: 'running', model_requested: 'm', model_served: 'm', latency_ms: 900 }),
      toTurnRow({ turn_id: 'tz', step_index: 2, status: 'pending', participant_id: 'p_z' }),
    ])

    const steps = timeline(feed)
    expect(steps.map((s) => [s.stepIndex, s.status, s.turns.map((t) => t.turnId)])).toEqual([
      [0, 'completed', ['tb', 'ta']],
      [1, 'running', ['tc']],
      [2, 'unknown', ['tz']],
    ])
    // A REST row read before the turn finished must not roll back the event status.
    expect(feed.turns.ta).toMatchObject({ status: 'accepted', modelServed: 'm', latencyMs: 900 })
  })

  it('files the report writer, who writes after the run, last and not under step 1', () => {
    const feed = createFeed()
    applyFrame(feed, ev(1, 'step_started', { step_index: 0, protocol_path: 'sequence/0:independent', turn_ids: ['ta'] }))
    applyFrame(feed, ev(2, 'step_completed', { step_index: 0, status: 'completed' }))
    applyFrame(feed, ev(3, 'step_started', { step_index: 1, protocol_path: 'sequence/1:synthesize', turn_ids: ['ts'] }))
    applyFrame(feed, ev(4, 'step_completed', { step_index: 1, status: 'completed' }))
    applyFrame(feed, ev(5, 'turn_started', { turn_id: 'tw', participant_id: 'p_report_writer', kind: 'write', step_index: null }))

    let steps = timeline(feed)
    expect(steps.map((s) => [s.stepIndex, s.status, s.turns.map((t) => t.turnId)])).toEqual([
      [0, 'completed', ['ta']],
      [1, 'completed', ['ts']],
      [OFF_ROUTE, 'running', ['tw']],
    ])
    expect(phaseName(steps[2]!)).toBe('report')

    // Read back from the turns endpoint, a null step stays off the route too.
    const rest = createFeed()
    mergeTurnRows(rest, [toTurnRow({ turn_id: 'tw', step_index: null, kind: 'write', status: 'accepted' }), toTurnRow({ turn_id: 'ta', step_index: 0, kind: 'assess', status: 'accepted' })])
    steps = timeline(rest)
    expect(steps.map((s) => [s.stepIndex, s.status, s.turns.map((t) => t.turnId)])).toEqual([
      [0, 'unknown', ['ta']],
      [OFF_ROUTE, 'completed', ['tw']],
    ])
  })
})

describe('human turns', () => {
  const ev = (seq: number, type: string, data: Record<string, unknown>): FeedEvent => ({ seq, type, data, createdAt: null })
  const schema = { type: 'object', properties: { a: { type: 'string' } } }

  function waiting() {
    const feed = createFeed()
    applyFrame(feed, ev(1, 'run_started', {}))
    applyFrame(feed, ev(2, 'step_started', { step_index: 0, turn_ids: ['th'] }))
    applyFrame(feed, ev(3, 'human_turn_awaiting', { turn_id: 'th', participant_id: 'p_h', kind: 'assess', schema, contract: 'Answer.' }))
    return feed
  }

  it('keeps the task and follows run_resumed back to running', () => {
    const feed = waiting()
    expect(feed.status).toBe('awaiting_human')
    expect(feed.humanTasks.th).toMatchObject({ participantId: 'p_h', schema, contract: 'Answer.' })
    applyFrame(feed, ev(4, 'turn_accepted', { turn_id: 'th', status: 'accepted' }))
    expect(feed.status).toBe('awaiting_human')
    applyFrame(feed, ev(5, 'run_resumed', { from: 'awaiting_human' }))
    expect(feed.status).toBe('running')
  })

  it('reads an older stream without run_resumed as running once the next turn starts', () => {
    const feed = waiting()
    applyFrame(feed, ev(4, 'turn_accepted', { turn_id: 'th', status: 'accepted' }))
    applyFrame(feed, ev(5, 'step_started', { step_index: 1, turn_ids: ['tn'] }))
    applyFrame(feed, ev(6, 'turn_started', { turn_id: 'tn', participant_id: 'p_a', step_index: 1 }))
    expect(feed.status).toBe('running')
  })

  it('refetches the ledger on ledger_appended, not on the intervention event itself', () => {
    const feed = createFeed()
    applyFrame(feed, ev(1, 'intervention', { event_id: 'e9' }))
    expect(feed.ledgerVersion).toBe(0)
    applyFrame(feed, ev(2, 'ledger_appended', { event_ids: ['e9'] }))
    expect(feed.ledgerVersion).toBe(1)
  })
})

describe('run status', () => {
  const ev = (seq: number, type: string, data: Record<string, unknown>): FeedEvent => ({ seq, type, data, createdAt: null })

  it('never reads a failed or cancelled run as completed on the run_stopped that precedes its closing event', () => {
    for (const [reason, closing, status] of [['quorum_failed', 'run_failed', 'failed'], ['cancelled', 'run_cancelled', 'cancelled'], ['max_rounds', 'run_completed', 'completed']] as const) {
      const feed = createFeed()
      const seen: unknown[] = []
      applyFrame(feed, ev(1, 'run_started', {}))
      applyFrame(feed, ev(2, 'run_stopped', { reason, detail: '' }))
      seen.push(feed.status)
      applyFrame(feed, ev(3, closing, { reason, detail: '' }))
      seen.push(feed.status)
      expect(seen).toEqual([status, status])
    }
  })
})

describe('settled', () => {
  it('reads the open steps and turns of a stopped run as interrupted and leaves the finished ones', () => {
    const turn = (turnId: string, status: string) => ({ turnId, status }) as ReturnType<typeof timeline>[number]['turns'][number]
    const steps = settled([
      { stepIndex: 0, protocolPath: 'a', asOfSeq: null, turnIds: [], status: 'completed', turns: [turn('t1', 'accepted')] },
      { stepIndex: 1, protocolPath: 'b', asOfSeq: null, turnIds: [], status: 'running', turns: [turn('t2', 'accepted'), turn('t3', 'running')] },
    ])
    expect(steps.map((s) => s.status)).toEqual(['completed', 'interrupted'])
    expect(steps[1]!.turns.map((t) => t.status)).toEqual(['accepted', 'interrupted'])
  })
})

describe('phaseNowOf', () => {
  const step = (i: number, phase: string, status: string): TimelineStep => ({ stepIndex: i, protocolPath: `sequence/${i}:${phase}`, asOfSeq: null, turnIds: [], status, turns: [] })
  const phases = ['independent', 'human_gate', 'moderated_debate', 'synthesize']

  it('counts the running step against the whole route and names the work, not the phase id', () => {
    const first = [step(0, 'independent', 'running')]
    expect(phaseNowOf(first, phasesAhead(first, phases).length)).toEqual({ index: 1, total: 4, name: 'independent assessments' })
    const third = [step(0, 'independent', 'completed'), step(1, 'human_gate', 'completed'), step(2, 'moderated_debate', 'running')]
    expect(phaseNowOf(third, phasesAhead(third, phases).length)).toEqual({ index: 3, total: 4, name: 'moderated debate' })
    expect(phaseNowOf([step(0, 'independent', 'completed')], 3)).toBeNull()
  })
})
