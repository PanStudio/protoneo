import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import type { components } from '../../kernel/api/schema'
import { useKernelServices } from '../../kernel/services'

export type WriteSession = components['schemas']['Session']
/** A listed session with where it stands: turn counts, the latest turn and any turn at work. */
export type WriteSessionSummary = components['schemas']['SessionSummary']
export type TurnBrief = components['schemas']['TurnBrief']
export type Verdict = NonNullable<components['schemas']['SetVerdict']['verdict']>
export type WriteTurn = components['schemas']['Turn']
export type WriteEvent = components['schemas']['WriteEvent']
export type Weakness = components['schemas']['Weakness']
export type ReviewPreview = components['schemas']['ReviewPreview']
export type BrowseResult = components['schemas']['BrowseResult']
export type Verification = components['schemas']['Verification']
export type DiffView = components['schemas']['DiffView']
export type ReviewJob = components['schemas']['JobView']
export type WriterView = components['schemas']['WriterView']

const TERMINAL = new Set(['completed', 'failed', 'cancelled'])
/** How long one summaries read answers every asker; the drive bar's nudge waits past it. */
const SHARED_MS = 1500

function failure(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause)
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

export const useWriteStore = defineStore('app-write', () => {
  const { api } = useKernelServices()
  const sessions = shallowRef<WriteSessionSummary[]>([])
  const session = shallowRef<WriteSession | null>(null)
  const turns = shallowRef<WriteTurn[]>([])
  const turn = shallowRef<WriteTurn | null>(null)
  const events = shallowRef<WriteEvent[]>([])
  const diff = shallowRef<DiffView | null>(null)
  const weaknesses = shallowRef<Weakness[]>([])
  const preview = shallowRef<ReviewPreview | null>(null)
  const browseResult = shallowRef<BrowseResult | null>(null)
  const verifications = shallowRef<Verification[]>([])
  const reviewJobs = shallowRef<ReviewJob[]>([])
  /** PanCode agents that may edit the manuscript, PanWrite's writers among them. */
  const writers = shallowRef<WriterView[]>([])
  /** The agent the next turn runs: a writer's id, 'main' for PanCode's main agent, or '' for the server's default. */
  const writer = ref('')
  /** The turn whose verdict is being saved. */
  const deciding = ref<string | null>(null)
  /** Why a turn's verdict did not save, by turn; cleared when it is tried again. */
  const verdictError = shallowRef<Readonly<Record<string, string>>>({})
  const loading = ref(false)
  const busy = ref(false)
  const following = ref(false)
  const error = ref<string | null>(null)
  /** The server has no session at the address loaded last. */
  const missing = ref(false)
  let streamAbort: AbortController | null = null
  // The drive bar, Home and the list ask for the summaries within a beat of each
  // other; they share one read for a moment. A write here, or news of a turn's
  // state, drops it.
  let shared: { at: number; read: Promise<WriteSessionSummary[]> } | null = null

  async function run<T>(task: () => Promise<T>): Promise<T> {
    busy.value = true
    error.value = null
    try {
      return await task()
    } catch (cause) {
      error.value = failure(cause)
      throw cause
    } finally {
      shared = null
      busy.value = false
    }
  }

  /** The session summaries alone, for counts kept elsewhere: the list, its loading and its error stay untouched. */
  function summaries(): Promise<WriteSessionSummary[]> {
    if (shared && Date.now() - shared.at < SHARED_MS) return shared.read
    const mine = { at: Date.now(), read: api.get('/api/v1/apps/write/sessions/summary') }
    shared = mine
    mine.read.catch(() => {
      if (shared === mine) shared = null
    })
    return mine.read
  }

  async function loadSessions(): Promise<void> {
    loading.value = true
    error.value = null
    try {
      sessions.value = await summaries()
    } catch (cause) {
      error.value = failure(cause)
    } finally {
      loading.value = false
    }
  }

  async function browse(path?: string): Promise<BrowseResult> {
    return run(async () => {
      const result = await api.get('/api/v1/apps/write/browse', { query: path ? { path } : {} })
      browseResult.value = result
      return result
    })
  }

  /** Writers belong to one session's workspace, so another session starts with none. */
  function showSession(next: WriteSession): void {
    if (session.value?.session_id !== next.session_id) {
      writers.value = []
      writer.value = ''
    }
    session.value = next
  }

  async function createSession(workspacePath: string, activeFile: string, runId?: string): Promise<WriteSession> {
    return run(async () => {
      const made = await api.post('/api/v1/apps/write/sessions', {
        body: {
          workspace_path: workspacePath,
          active_file: activeFile,
          origin_review_run_id: runId || null,
        },
      })
      sessions.value = [{ ...made, turns: 0, edits: 0, waiting: 0, latest: null, active: null }, ...sessions.value]
      showSession(made)
      return made
    })
  }

  async function loadSession(sessionId: string): Promise<void> {
    loading.value = true
    error.value = null
    missing.value = false
    try {
      const [loaded, history, checks] = await Promise.all([
        api.get('/api/v1/apps/write/sessions/{session_id}', { path: { session_id: sessionId } }),
        api.get('/api/v1/apps/write/sessions/{session_id}/turns', { path: { session_id: sessionId } }),
        api.get('/api/v1/apps/write/sessions/{session_id}/verifications', { path: { session_id: sessionId } }),
      ])
      showSession(loaded)
      turns.value = history
      verifications.value = checks
    } catch (cause) {
      error.value = failure(cause)
      missing.value = cause instanceof ApiError && cause.status === 404
    } finally {
      loading.value = false
    }
  }

  async function loadWeaknesses(runId: string): Promise<void> {
    loading.value = true
    error.value = null
    try {
      weaknesses.value = await api.get('/api/v1/apps/write/reviews/{run_id}/weaknesses', {
        path: { run_id: runId },
      })
    } catch (cause) {
      error.value = failure(cause)
    } finally {
      loading.value = false
    }
  }

  async function previewHandoff(sessionId: string, runId: string, ids: string[]): Promise<ReviewPreview> {
    return run(async () => {
      const result = await api.post('/api/v1/apps/write/from-review/preview', {
        body: { session_id: sessionId, run_id: runId, weakness_ids: ids },
      })
      preview.value = result
      return result
    })
  }

  function clearPreview(): void {
    preview.value = null
  }

  async function launchHandoff(sessionId: string): Promise<WriteTurn> {
    const selected = preview.value
    if (!selected) throw new Error('Preview the task before starting the turn')
    return run(async () => {
      const made = await api.post('/api/v1/apps/write/from-review', {
        body: {
          session_id: sessionId,
          run_id: selected.run_id,
          weakness_ids: selected.selected_weakness_ids,
          expected_file_sha256: selected.active_file_sha256,
          writer: writer.value || null,
        },
      })
      turns.value = [made, ...turns.value]
      turn.value = made
      preview.value = null
      return made
    })
  }

  async function launchTask(sessionId: string, task: string): Promise<WriteTurn> {
    return run(async () => {
      const made = await api.post('/api/v1/apps/write/turns', { body: { session_id: sessionId, task, writer: writer.value || null } })
      turns.value = [made, ...turns.value]
      turn.value = made
      return made
    })
  }

  async function loadTurn(turnId: string): Promise<WriteTurn> {
    const loaded = await api.get('/api/v1/apps/write/turns/{turn_id}', { path: { turn_id: turnId } })
    shared = null
    turn.value = loaded
    turns.value = [loaded, ...turns.value.filter((item) => item.turn_id !== turnId)]
    return loaded
  }

  async function loadDiff(turnId: string): Promise<void> {
    diff.value = await api.get('/api/v1/apps/write/turns/{turn_id}/diff', { path: { turn_id: turnId } })
  }

  /** A turn's saved events, without touching the followed turn's. */
  async function turnEvents(turnId: string): Promise<WriteEvent[]> {
    let cursor = 0
    let recent: WriteEvent[] = []
    while (true) {
      const page = await api.get('/api/v1/apps/write/turns/{turn_id}/events', {
        path: { turn_id: turnId }, query: { after: cursor },
      })
      recent = [...recent, ...page].slice(-500)
      cursor = page.at(-1)?.event_id ?? cursor
      if (page.length < 200) break
    }
    return recent
  }

  async function loadEvents(turnId: string): Promise<void> {
    events.value = await turnEvents(turnId)
  }

  function stopFollowing(): void {
    streamAbort?.abort()
    streamAbort = null
    following.value = false
  }

  async function follow(turnId: string): Promise<void> {
    stopFollowing()
    const abort = new AbortController()
    streamAbort = abort
    following.value = true
    error.value = null
    try {
      await loadEvents(turnId)
      let cursor = events.value.at(-1)?.event_id ?? 0
      while (!abort.signal.aborted) {
        const current = await loadTurn(turnId)
        if (TERMINAL.has(current.status)) break
        try {
          for await (const message of api.stream('/api/v1/apps/write/turns/{turn_id}/stream', {
            path: { turn_id: turnId }, query: { after: cursor }, signal: abort.signal,
          })) {
            if (message.event === 'end') break
            if (message.event !== 'update') continue
            const item = JSON.parse(message.data) as WriteEvent
            if (typeof item.event_id !== 'number' || item.event_id <= cursor) continue
            cursor = item.event_id
            events.value = [...events.value, item].slice(-500)
            if (item.body.type === 'write_status' && typeof item.body.status === 'string') {
              shared = null
              turn.value = turn.value ? { ...turn.value, status: item.body.status as WriteTurn['status'] } : null
            }
          }
          const refreshed = await loadTurn(turnId)
          if (TERMINAL.has(refreshed.status)) break
        } catch (cause) {
          if (abort.signal.aborted) break
          error.value = failure(cause)
        }
        await wait(1000)
      }
      if (!abort.signal.aborted) await Promise.all([loadTurn(turnId), loadDiff(turnId), loadEvents(turnId)])
    } finally {
      if (streamAbort === abort) streamAbort = null
      following.value = false
    }
  }

  /** Keeps or sets aside the edit a turn proposed; `null` takes your word back. */
  async function setVerdict(turnId: string, verdict: Verdict | null): Promise<void> {
    deciding.value = turnId
    const { [turnId]: _was, ...rest } = verdictError.value
    verdictError.value = rest
    try {
      const saved = await api.put('/api/v1/apps/write/turns/{turn_id}/verdict', { path: { turn_id: turnId }, body: { verdict } })
      turns.value = turns.value.map((item) => (item.turn_id === turnId ? saved : item))
      if (turn.value?.turn_id === turnId) turn.value = saved
    } catch (cause) {
      verdictError.value = { ...verdictError.value, [turnId]: failure(cause) }
    } finally {
      shared = null
      deciding.value = null
    }
  }

  async function cancel(turnId: string): Promise<void> {
    await run(async () => {
      turn.value = await api.post('/api/v1/apps/write/turns/{turn_id}/cancel', {
        path: { turn_id: turnId },
      })
      await Promise.all([loadTurn(turnId), loadDiff(turnId), loadEvents(turnId)])
    })
  }

  async function verify(turnId: string, programId: 'self_check' | 'advisor_feedback'): Promise<Verification> {
    return run(async () => {
      const linked = await api.post('/api/v1/apps/write/turns/{turn_id}/verify', {
        path: { turn_id: turnId }, body: { program_id: programId },
      })
      verifications.value = [linked, ...verifications.value]
      return linked
    })
  }

  /** The writers PanCode offers in this session's workspace. Without PanCode the list is empty
   * and the server reports it at launch. */
  async function loadWriters(sessionId: string): Promise<void> {
    let found: { writers: typeof writers.value; default: string } = { writers: [], default: '' }
    try {
      found = await api.get('/api/v1/apps/write/sessions/{session_id}/writers', { path: { session_id: sessionId } })
    } catch {
      // No writers offered: the picker stays empty and the server chooses.
    }
    // A reply for a session the user already left must not replace the current session's writers.
    if (session.value?.session_id !== sessionId) return
    writers.value = found.writers
    writer.value = found.default
  }

  async function loadReviewJobs(): Promise<void> {
    reviewJobs.value = await api.get('/api/v1/apps/review/jobs', { query: { limit: 1000 } })
  }

  return {
    sessions, session, turns, turn, events, diff, weaknesses, preview, browseResult,
    verifications, reviewJobs, writers, writer, deciding, verdictError, loading, busy, following, error, missing,
    summaries, loadSessions, browse, createSession, loadSession, loadWeaknesses, previewHandoff,
    clearPreview, launchHandoff, launchTask, loadTurn, loadDiff, turnEvents, loadEvents, follow,
    stopFollowing, setVerdict, cancel, verify, loadReviewJobs, loadWriters,
  }
})
