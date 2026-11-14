import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import { STEP_MS, useReplay } from './replay'

const event = (seq: number): LedgerEntry => ({
  eventId: `e${seq}`, seq, turnId: null, speaker: 'p', kind: 'claim', criterionId: null, targets: [], addressedTo: [], text: '', value: null, confidence: null,
  citations: [], verification: 'verified', tags: [], valid: true, createdAt: null,
})

function replayOf(seqs: number[]) {
  const scope = effectScope()
  const replay = scope.run(() => useReplay(() => seqs.map(event)))!
  return { replay, scope }
}

describe('record replay', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('plays the events in ledger order and stops on the last one', () => {
    const { replay } = replayOf([30, 10, 20])
    replay.play()
    expect(replay.current.value?.seq).toBe(10)
    vi.advanceTimersByTime(STEP_MS)
    expect(replay.current.value?.seq).toBe(20)
    vi.advanceTimersByTime(STEP_MS)
    expect(replay.current.value?.seq).toBe(30)
    expect(replay.playing.value).toBe(false)
    vi.advanceTimersByTime(STEP_MS * 3)
    expect(replay.current.value?.seq).toBe(30)
  })

  it('continues from the event the reader stood at, and starts over from the end', () => {
    const { replay } = replayOf([1, 2, 3, 4])
    replay.standAt('e2')
    vi.advanceTimersByTime(STEP_MS * 2)
    expect(replay.current.value?.seq).toBe(2)
    replay.play()
    vi.advanceTimersByTime(STEP_MS)
    expect(replay.current.value?.seq).toBe(3)
    replay.seek(3)
    replay.pause()
    replay.play()
    expect(replay.current.value?.seq).toBe(1)
  })

  it('steps within the record, goes back to now, and stops its timer with its scope', () => {
    const { replay, scope } = replayOf([1, 2, 3])
    replay.step(-1)
    expect(replay.current.value?.seq).toBe(3)
    replay.step(1)
    expect(replay.current.value?.seq).toBe(3)
    replay.stop()
    expect(replay.at.value).toBeNull()
    replay.play()
    scope.stop()
    vi.advanceTimersByTime(STEP_MS * 3)
    expect(replay.current.value?.seq).toBe(1)
  })

  it('goes faster at a higher speed', () => {
    const { replay } = replayOf([1, 2, 3])
    replay.play()
    replay.setSpeed(3)
    vi.advanceTimersByTime(STEP_MS / 3)
    expect(replay.current.value?.seq).toBe(2)
  })
})
