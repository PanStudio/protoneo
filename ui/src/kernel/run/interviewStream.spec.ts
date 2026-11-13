import { describe, expect, it } from 'vitest'
import type { ApiClient, StreamMessage } from '../api/client'
import { ApiError } from '../api/problem'
import { noStreamRoute, streamInterview } from './interviewStream'

const ANSWER = {
  run_id: 'run_1', turn_id: 't_1', participant_id: 'p_skeptic', asker: 'probe:human', question: 'Why?',
  as_of_seq: 9, status: 'accepted', text: 'Because the baseline is old.', citations: [], model_requested: 'm',
}

function api(messages: [string, unknown][]): ApiClient {
  return {
    async *streamPost(): AsyncIterable<StreamMessage> {
      for (const [event, data] of messages) yield { event, id: null, data: JSON.stringify(data) }
    },
  } as unknown as ApiClient
}

const BODY = { participant_id: 'p_skeptic', question: 'Why?', citations: [] }

describe('streamInterview', () => {
  it('shows each event as it is written, drops a restart, and ends on the checked answer', async () => {
    const seen: string[] = []
    const answer = await streamInterview(api([
      ['draft', { index: 0, text: 'Becau' }],
      ['restart', {}],
      ['draft', { index: 0, text: 'Because the ' }],
      ['draft', { index: 0, text: 'baseline is old.' }],
      ['draft', { index: 1, text: 'A note.' }],
      ['done', { event: 'done', answer: ANSWER }],
    ]), 'run_1', BODY, (text) => seen.push(text))
    expect(seen).toEqual(['Becau', '', 'Because the ', 'Because the baseline is old.', 'Because the baseline is old.\n\nA note.'])
    expect(answer.text).toBe('Because the baseline is old.')
    expect(answer.status).toBe('accepted')
  })

  it('turns an error event or a cut stream into an ApiError the composer can show', async () => {
    await expect(streamInterview(api([['error', { detail: 'No such seat.' }]]), 'run_1', BODY, () => {})).rejects.toMatchObject({ detail: 'No such seat.' })
    await expect(streamInterview(api([['draft', { index: 0, text: 'Be' }]]), 'run_1', BODY, () => {})).rejects.toBeInstanceOf(ApiError)
  })

  it('falls back only when the server has no stream route', () => {
    const problem = (status: number, detail: string) => new ApiError({ type: 'about:blank', title: 'x', status, detail })
    expect(noStreamRoute(problem(404, 'Not Found'))).toBe(true)
    expect(noStreamRoute(problem(405, 'Method Not Allowed'))).toBe(true)
    expect(noStreamRoute(problem(404, 'participant p_x is not in run run_1'))).toBe(false)
    expect(noStreamRoute(new Error('offline'))).toBe(false)
  })
})
