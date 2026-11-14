import { describe, expect, it } from 'vitest'
import { elapsedSeconds, eventText, groupViolations, modelWhere, runWords, seatWords, streamProse, turnFailure, turnTitle, turnVerb } from './display'

describe('runWords', () => {
  it('keeps a raw exception out of the headline', () => {
    expect(runWords('failed', "KeyError: 'decision'", 'error')).toEqual({ label: 'Stopped by an error', detail: "KeyError: 'decision'" })
  })

  it('says a plain cause in the label', () => {
    expect(runWords('failed', 'Analysis timed out on gpu.', null)).toEqual({ label: 'Stopped: Analysis timed out on gpu' })
    expect(runWords('failed', null, 'error')).toEqual({ label: 'Stopped by an error' })
  })

  it('turns a kernel stop code into people words and keeps the code as detail', () => {
    const code = 'independent:quorum_failed (4 of 5 turns accepted, 5 needed)'
    expect(runWords('failed', code, `quorum_failed: ${code}`)).toEqual({
      label: 'Stopped: 4 turns accepted, 5 needed',
      detail: code,
      sentence: 'The independent phase needed 5 accepted turns and got 4, so the run stopped.',
    })
    expect(runWords('failed', `quorum_failed: ${code}`).sentence).toBe('The independent phase needed 5 accepted turns and got 4, so the run stopped.')
    expect(runWords('failed', 'moderated_debate:budget').label).toBe('Stopped: the moderated debate phase hit its budget')
  })

  it('names who holds a waiting, paused or cancelled run and leaves the rest to the kernel label', () => {
    expect(runWords('awaiting_human').label).toBe('Waiting on you')
    expect(runWords('paused').label).toBe('Paused by you')
    expect(runWords('cancelled').label).toBe('Stopped: cancelled by you')
    expect(runWords('completed')).toEqual({})
  })
})

describe('modelWhere', () => {
  it('reads the node a route names', () => {
    expect(modelWhere('claude/claude-sonnet-5-5')).toBe('cloud')
    expect(modelWhere('gpu/qwopus3.8-27b')).toBe('network')
    expect(modelWhere('localhost/qwen3')).toBe('local')
    expect(modelWhere(null)).toBeNull()
  })
})

describe('groupViolations', () => {
  it('folds one problem about many names into one line, with where it was found', () => {
    const tail = " is not a participant; use a label shown in the ledger, such as 'Panelist A'"
    const list = ['c1', 'c2'].flatMap((c) => ['cost', 'risk'].map((n) => `${c} (claim): addressed_to '${n}'${tail}`))
    expect(groupViolations([...list, 'c2 (claim): cites a span that does not exist', 'output is not JSON'])).toEqual([
      `addressed_to 'cost' or 'risk'${tail} (in c1 and c2)`,
      'cites a span that does not exist (in c2)',
      'output is not JSON',
    ])
  })
})

describe('streamProse', () => {
  it('reads the texts a turn has streamed so far, the last one unfinished', () => {
    const raw = '```json\n{"contributions": [{"kind": "claim", "text": "B meets \\"the 200 ms\\" driver."}, {"kind": "note", "text": "C needs a map si'
    expect(streamProse(raw)).toEqual(['B meets "the 200 ms" driver.', 'C needs a map si'])
    expect(streamProse('{"contributions": [{"kind": "cl')).toEqual([])
    expect(streamProse('The record supports B.')).toBeNull()
  })
})

describe('turnFailure', () => {
  it('names the missing sign-in and points at subscriptions', () => {
    const f = turnFailure('LoginRequired: log in with your ChatGPT subscription to use codex/ models')
    expect(f.says).toBe("This seat's model needs your ChatGPT sign-in.")
    expect(f.fix?.to).toBe('/settings/subscriptions')
    expect(f.detail).toContain('LoginRequired')
    expect(turnFailure('LoginRequired: the ChatGPT login could not be refreshed; log in again (400)').says).toBe("Your ChatGPT sign-in for this seat's model has expired.")
    expect(turnFailure('LoginRequired: Claude is not logged in on this machine. Run `claude auth login`, then retry.').says).toContain('your Claude sign-in')
  })

  it('says other exceptions plainly and keeps prose as it is', () => {
    expect(turnFailure('TimeoutError: the model took longer than 600 s.').says).toBe('This turn failed: the model took longer than 600 s.')
    expect(turnFailure('RuntimeError: ').says).toBe('This turn stopped on an error.')
    expect(turnFailure('The seat gave up.')).toEqual({ says: 'The seat gave up.', fix: null, detail: null })
  })
})

describe('eventText', () => {
  it("reads the system's decisions as sentences", () => {
    expect(eventText({ speaker: 'system', kind: 'decision', text: 'no current stances; not assessed' })).toBe('Not assessed. No seat took a stance on it.')
    expect(eventText({ speaker: 'system', kind: 'decision', text: 'median of 2 current stances' })).toBe('The median of 2 stances.')
    expect(eventText({ speaker: 'system', kind: 'decision', text: 'chair decision e14 by chair' })).toBe("The chair's decision, e14.")
  })

  it('leaves what a seat said, and unknown notes, as written', () => {
    expect(eventText({ speaker: 'reader_1', kind: 'decision', text: 'median of 2 current stances' })).toBe('median of 2 current stances')
    expect(eventText({ speaker: 'system', kind: 'decision', text: 'something new' })).toBe('something new')
  })
})

describe('turnVerb and turnTitle', () => {
  it('name the judge, cross-examination and clerk turns in words', () => {
    expect(turnVerb('adjudicate')).toBe('adjudicates')
    expect(turnVerb('cross_examine')).toBe('cross-examines')
    expect(turnVerb('clerk')).toBe('files an answer')
    expect(turnTitle('adjudicate')).toBe('Ruling')
    expect(turnTitle('cross_examine', 2)).toBe('Cross-examination, round 2')
  })

  it('fall back to the kind itself for one they do not know', () => {
    expect(turnVerb('red_team')).toBe('red team')
    expect(turnTitle('red_team')).toBe('Red team')
  })
})

describe('elapsedSeconds', () => {
  it('reads the clock from start to finish, not the turns summed', () => {
    expect(elapsedSeconds({ createdAt: '2026-01-01T00:00:00Z', startedAt: '2026-01-01T00:00:05Z', finishedAt: '2026-01-01T00:05:35Z' })).toBe(330)
    expect(elapsedSeconds({ createdAt: '2026-01-01T00:00:00Z', startedAt: null, finishedAt: '2026-01-01T00:01:00Z' })).toBe(60)
  })

  it('says nothing until the run finishes', () => {
    expect(elapsedSeconds({ createdAt: '2026-01-01T00:00:00Z', startedAt: '2026-01-01T00:00:05Z', finishedAt: null })).toBeNull()
    expect(elapsedSeconds(null)).toBeNull()
  })
})

describe('seatWords', () => {
  const seat = (role: string, capabilities: string[], kind = 'ai') => ({ role, kind, capabilities })

  it('counts a review run the way its job page does, without the human chair', () => {
    const review = [
      ...['Technical', 'Novelty', 'Clarity', 'Skeptic'].map((r) => seat(r, ['respond', 'assess'])),
      seat('Synthesizer', ['synthesize']),
      seat('Chair', ['moderate'], 'human'),
    ]
    expect(seatWords(review)).toBe('4 panelists and a synthesizer')
  })

  it('names decision seats as the decision page does', () => {
    const decision = [
      ...['Technical', 'Cost', 'Operations'].map((r) => seat(`${r} assessor`, ['assess'])),
      ...['A', 'B', 'C'].map((o) => seat(`Advocate for option ${o}`, ['respond'])),
      seat('Judge', ['adjudicate']),
    ]
    expect(seatWords(decision)).toBe('3 assessors, 3 advocates and a judge')
  })

  it('says nothing for a run with only a human in it', () => {
    expect(seatWords([seat('You', ['moderate'], 'human')])).toBe('')
  })
})
