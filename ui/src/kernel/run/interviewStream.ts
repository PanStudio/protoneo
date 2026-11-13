// Asking a seat with its answer written as you watch. The server sends `draft`
// pieces of the answer's events while the model writes them, `restart` when the
// model starts over, then `done` with the checked answer. A server without the
// stream route answers 404 or 405 before anything streams; the caller then asks
// the plain route instead.
import type { ApiClient } from '../api/client'
import { ApiError } from '../api/problem'
import type { components } from '../api/schema'
import { toInterviewAnswer, type InterviewAnswer } from './adapters'

export type InterviewBody = components['schemas']['InterviewRequest']

/** True when the server has no stream route, so the plain route should answer. */
export function noStreamRoute(cause: unknown): boolean {
  return cause instanceof ApiError && (cause.status === 405 || (cause.status === 404 && cause.detail === 'Not Found'))
}

/** The draft so far: each event's text, in order, a blank line between. */
export function draftText(pieces: readonly string[]): string {
  return pieces.filter((p) => p.trim()).join('\n\n')
}

export async function streamInterview(
  api: ApiClient,
  runId: string,
  body: InterviewBody,
  onDraft: (text: string) => void,
): Promise<InterviewAnswer> {
  let pieces: string[] = []
  const stream = api.streamPost('/api/v1/runs/{id}/interviews/stream', { path: { id: runId }, body })
  for await (const message of stream) {
    const data = parse(message.data)
    if (message.event === 'draft' && typeof data.index === 'number' && typeof data.text === 'string') {
      pieces = [...pieces]
      pieces[data.index] = (pieces[data.index] ?? '') + data.text
      onDraft(draftText(pieces))
    } else if (message.event === 'restart') {
      pieces = []
      onDraft('')
    } else if (message.event === 'done') {
      return toInterviewAnswer(data.answer)
    } else if (message.event === 'error') {
      throw failed(typeof data.detail === 'string' ? data.detail : 'The interview stopped.')
    }
  }
  throw failed('The answer stopped before it finished. If the seat answered, it is in the record.')
}

function parse(raw: string): Record<string, unknown> {
  try {
    const value: unknown = JSON.parse(raw)
    return value && typeof value === 'object' ? (value as Record<string, unknown>) : {}
  } catch {
    return {}
  }
}

function failed(detail: string): ApiError {
  return new ApiError({ type: 'urn:protoneo:ui:interview-stream', title: 'The interview stopped', status: 502, detail })
}
