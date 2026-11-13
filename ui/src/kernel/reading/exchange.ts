// An answer as it streams. Text arrives per attempt and paragraph, and the
// unstated sentence whole; a restart drops everything an earlier attempt wrote,
// and only the final exchange from `done` carries verified citations. Until
// then the draft is just words.
import type { Anchor, ReaderEvent, ReaderExchange, ReaderPhase } from './types'

export interface LiveExchange {
  question: string
  anchor: Anchor
  /** The stored exchange: from `started`, then the verified one from `done`. */
  exchange: ReaderExchange | null
  phase: ReaderPhase | null
  detail: string
  attempt: number
  /** Paragraphs of the current attempt, unverified. */
  draft: string[]
  /** What the current attempt says the source does not say, unverified; '' until it arrives. */
  unstated: string
  restarts: string[]
  error: string | null
  finished: boolean
}

export function startLive(question: string, anchor: Anchor): LiveExchange {
  return { question, anchor, exchange: null, phase: 'reading', detail: '', attempt: 1, draft: [], unstated: '', restarts: [], error: null, finished: false }
}

/** The live answer for `attempt`: a later attempt without its restart event still replaces the old text. */
function at(live: LiveExchange, attempt: number): LiveExchange {
  return attempt > live.attempt ? { ...live, attempt, draft: [], unstated: '' } : live
}

export function parseEvent(data: string): ReaderEvent | null {
  try {
    const parsed: unknown = JSON.parse(data)
    if (parsed && typeof parsed === 'object' && typeof (parsed as { event?: unknown }).event === 'string') return parsed as ReaderEvent
  } catch {
    // A malformed frame is skipped; the final event still decides the outcome.
  }
  return null
}

export function applyEvent(live: LiveExchange, event: ReaderEvent): LiveExchange {
  if (live.finished) return live
  switch (event.event) {
    case 'started':
      return { ...live, exchange: event.exchange }
    case 'status':
      return { ...live, phase: event.phase, detail: event.detail ?? '' }
    case 'delta': {
      if (event.attempt < live.attempt) return live
      const next = at(live, event.attempt)
      const draft = [...next.draft]
      while (draft.length <= event.paragraph) draft.push('')
      draft[event.paragraph] += event.text
      return { ...next, draft, phase: 'writing' }
    }
    case 'unstated':
      if (event.attempt < live.attempt) return live
      return { ...at(live, event.attempt), unstated: event.text }
    case 'restart':
      return { ...live, attempt: event.attempt, draft: [], unstated: '', restarts: [...live.restarts, event.reason], phase: 'thinking' }
    case 'done':
      return { ...live, exchange: event.exchange, phase: null, detail: '', finished: true }
    case 'error':
      return { ...live, error: event.detail, phase: null, finished: true }
    default:
      // A kind added to the stream after this client was built changes nothing here.
      return live
  }
}
