// Per-run store for the run console. It owns the run's event feed (WebSocket
// with `after=seq` resume), the REST reads (run, turns, ledger, ledger state)
// and the run actions. One store instance exists per run id, so several
// consoles on the same run share one socket and one feed.
import { defineStore } from 'pinia'
import { computed, reactive, ref, shallowRef } from 'vue'
import { connectRunEvents, type ConnectionState, type RunEventsConnection, type RunEventsOptions } from '../api/events'
import { ApiError } from '../api/problem'
import {
  TERMINAL_RUN_STATUSES,
  toLedgerEntry,
  toPage,
  toRunInfo,
  toSnapshot,
  toTurnDetail,
  toTurnRow,
  toInterviewAnswer,
  type InterventionDraft,
  type InterviewAnswer,
  type LedgerEntry,
  type LedgerSnapshot,
  type RunInfo,
  type TurnDetail,
  type PassageCitation,
} from '../run/adapters'
import { noStreamRoute, streamInterview, type InterviewBody } from '../run/interviewStream'
import { applyFrame, createFeed, mergeTurnRows, normalizeFrame, resetTokens, settled, timeline, type Frame } from '../run/feed'
import { shareLabels } from '../record/seats'
import { stanceTrajectories } from '../run/stances'
import { useKernelServices } from '../services'
import type { LoadStatus } from './apps'

export type RunAction = 'start' | 'pause' | 'resume' | 'cancel'

/** How long an ended run's replay stays quiet before it is taken as whole. */
const REPLAY_QUIET_MS = 150

export interface RunStoreOptions {
  /** Replaces the WebSocket helper; tests pass a fake. */
  connect?: (runId: string, options: RunEventsOptions) => RunEventsConnection
}

function asApiError(cause: unknown): ApiError {
  if (cause instanceof ApiError) return cause
  throw cause
}

/** Runs `task` once, and once more if it was requested again while running. */
function toCitations(passages: readonly PassageCitation[] = []) {
  return passages.map((p) => ({ span_id: p.spanId, quote: p.quote, status: 'not_checked' as const }))
}

function coalesced(task: () => Promise<void>): () => Promise<void> {
  let running: Promise<void> | null = null
  let again = false
  const loop = async () => {
    do {
      again = false
      await task()
    } while (again)
    running = null
  }
  return () => {
    if (running) {
      again = true
      return running
    }
    running = loop()
    return running
  }
}

function runStoreSetup(runId: string, options: RunStoreOptions) {
  const { api } = useKernelServices()
  const connectFn = options.connect ?? connectRunEvents

  const run = shallowRef<RunInfo | null>(null)
  const status = ref<LoadStatus>('idle')
  const error = shallowRef<ApiError | null>(null)
  const feed = reactive(createFeed())
  const connection = ref<ConnectionState>('closed')
  const ledger = shallowRef<LedgerEntry[]>([])
  const snapshot = shallowRef<LedgerSnapshot | null>(null)
  const snapshotError = shallowRef<ApiError | null>(null)
  // False until the first ledger read settles, so views can tell "nothing was
  // written" from "not read yet" and not claim the former before they know.
  const ledgerKnown = ref(false)
  const turnDetails = reactive<Record<string, TurnDetail>>({})
  const pendingAction = ref<RunAction | null>(null)
  const actionError = shallowRef<ApiError | null>(null)
  let socket: RunEventsConnection | null = null

  // The stream replays a run from its first event. Applied frame by frame, a run
  // that has already ended walks the page back through every step it took (live
  // controls, a seat speaking) before it lands. So frames wait while the record
  // loads, and for an ended run until the replay goes quiet, then land together.
  let held: Frame[] | null = null
  let quiet: ReturnType<typeof setTimeout> | null = null
  const replaying = ref(false)

  function release(): void {
    if (quiet) clearTimeout(quiet)
    quiet = null
    const frames = held ?? []
    held = null
    replaying.value = false
    for (const frame of frames) if (!apply(frame)) break
  }

  function settle(): void {
    if (quiet) clearTimeout(quiet)
    quiet = setTimeout(release, REPLAY_QUIET_MS)
  }

  // Finished is final. While the stream replays a finished run's history the
  // feed passes through "running"; the stored end holds until the feed ends too.
  const runStatus = computed(() => {
    const stored = run.value?.status ?? null
    if (stored && TERMINAL_RUN_STATUSES.has(stored) && !TERMINAL_RUN_STATUSES.has(feed.status ?? '')) return stored
    return feed.status ?? stored
  })
  const isTerminal = computed(() => runStatus.value !== null && TERMINAL_RUN_STATUSES.has(runStatus.value))
  const criteria = computed(() => run.value?.criteria ?? [])
  const participants = computed(() => run.value?.participants ?? [])
  const steps = computed(() => (runStatus.value === 'failed' || runStatus.value === 'cancelled' ? settled(timeline(feed)) : timeline(feed)))
  const trajectories = computed(() => stanceTrajectories(criteria.value, participants.value, ledger.value))
  const awaitingHuman = computed(() => Object.values(feed.turns).filter((t) => t.status === 'awaiting_human'))
  /** The record, its ledger and the stream's replay are all in, so views can show the run whole, once. */
  const landed = computed(() => status.value === 'error' || (status.value === 'ready' && ledgerKnown.value && !replaying.value))

  async function loadRun(): Promise<void> {
    run.value = toRunInfo(await api.get('/api/v1/runs/{id}', { path: { id: runId } }))
  }

  const refreshTurns = coalesced(async () => {
    try {
      const body = await api.get('/api/v1/runs/{id}/turns', { path: { id: runId } })
      mergeTurnRows(feed, toPage(body, toTurnRow).items)
    } catch (cause) {
      error.value = asApiError(cause)
    }
  })

  const refreshLedger = coalesced(async () => {
    try {
      const body = await api.get('/api/v1/runs/{id}/ledger', { path: { id: runId } })
      ledger.value = toPage(body, toLedgerEntry).items.sort((a, b) => a.seq - b.seq)
    } catch (cause) {
      error.value = asApiError(cause)
    }
    try {
      snapshot.value = toSnapshot(await api.get('/api/v1/runs/{id}/state', { path: { id: runId } }))
      snapshotError.value = null
    } catch (cause) {
      snapshotError.value = asApiError(cause)
    }
    ledgerKnown.value = true
  })

  let loadTask: Promise<void> | null = null

  async function load(): Promise<void> {
    if (loadTask) return loadTask
    status.value = 'loading'
    error.value = null
    if (!run.value) {
      held ??= []
      replaying.value = true
    }
    loadTask = (async () => {
      // The run, its turns, ledger, state and seat labels in one read.
      const read = api.get('/api/v1/runs/{id}/console', { path: { id: runId } })
      shareLabels(runId, read.then((body) => body.labels.viewers))
      let body: Awaited<typeof read>
      try {
        body = await read
        run.value = toRunInfo(body.run)
      } catch (cause) {
        release()
        error.value = asApiError(cause)
        status.value = 'error'
        return
      }
      if (held) {
        if (TERMINAL_RUN_STATUSES.has(run.value.status)) settle()
        else release()
      }
      status.value = 'ready'
      mergeTurnRows(feed, toPage(body.turns, toTurnRow).items)
      ledger.value = toPage(body.ledger, toLedgerEntry).items.sort((a, b) => a.seq - b.seq)
      snapshot.value = toSnapshot(body.state)
      snapshotError.value = null
      ledgerKnown.value = true
    })().finally(() => {
      loadTask = null
    })
    return loadTask
  }

  function onFrame(raw: Parameters<RunEventsOptions['onEvent']>[0]): void {
    const frame = normalizeFrame(raw)
    if (!frame) return
    if (held) {
      held.push(frame)
      if (quiet) settle()
      return
    }
    apply(frame)
  }

  /** Applies one frame; false when it found a gap and the stream is resuming. */
  function apply(frame: Frame): boolean {
    const ledgerBefore = feed.ledgerVersion
    const result = applyFrame(feed, frame)
    if (result === 'gap') {
      // A skipped seq means the stream lost events. Resume from what we hold.
      reconnect()
      return false
    }
    if (result !== 'applied' || !('seq' in frame)) return true
    if (feed.ledgerVersion !== ledgerBefore) {
      const toSeq = typeof frame.data.to_seq === 'number' ? frame.data.to_seq : null
      const heldSeq = ledger.value[ledger.value.length - 1]?.seq ?? 0
      const snapSeq = snapshot.value?.seq ?? 0
      if (!loadTask && (toSeq === null || heldSeq < toSeq || snapSeq < toSeq)) {
        void refreshLedger()
      }
    }
    if (frame.type === 'turn_accepted' || frame.type === 'turn_failed') {
      const tid = typeof frame.data.turn_id === 'string' ? frame.data.turn_id : ''
      const existing = tid ? feed.turns[tid] : undefined
      // A turn the REST read already gave as finished is whole, models and all;
      // a human turn's model stays null for good.
      if (!loadTask && (!existing || (existing.modelServed === null && !existing.finishedAt))) {
        void refreshTurns()
      }
    }
    if (
      TERMINAL_RUN_STATUSES.has(feed.status ?? '') &&
      frame.type.startsWith('run_') &&
      !loadTask &&
      run.value?.status !== feed.status
    ) {
      void loadRun().catch(() => {})
    }
    return true
  }

  function connect(): void {
    if (socket) return
    let conn: RunEventsConnection | null = null
    let ended = false
    conn = connectFn(runId, {
      after: feed.lastSeq,
      onEvent: onFrame,
      onState: (state) => {
        connection.value = state
        // The server resends each open turn's token tail on subscribe.
        if (state === 'open') resetTokens(feed)
        if (state === 'closed' || state === 'unauthorized') {
          ended = true
          if (conn && socket === conn) socket = null
          if (run.value) release()
        }
      },
    })
    if (!ended) socket = conn
  }

  function disconnect(): void {
    const conn = socket
    socket = null
    conn?.close()
  }

  function reconnect(): void {
    disconnect()
    connect()
  }

  // Views attach while mounted; the socket lives while any view is attached.
  let viewers = 0

  function attach(live = true): void {
    viewers += 1
    if (status.value === 'idle' || status.value === 'error') void load()
    if (live) connect()
  }

  function detach(): void {
    viewers = Math.max(0, viewers - 1)
    if (viewers === 0) disconnect()
  }

  async function control(action: RunAction): Promise<void> {
    pendingAction.value = action
    actionError.value = null
    try {
      const path = { path: { id: runId } }
      const body =
        action === 'start'
          ? await api.post('/api/v1/runs/{id}/start', path)
          : action === 'pause'
            ? await api.post('/api/v1/runs/{id}/pause', path)
            : action === 'resume'
              ? await api.post('/api/v1/runs/{id}/resume', path)
              : await api.post('/api/v1/runs/{id}/cancel', path)
      if (body) run.value = { ...(run.value ?? toRunInfo(body)), status: toRunInfo(body).status }
      if (!socket && !isTerminal.value) connect()
    } catch (cause) {
      actionError.value = asApiError(cause)
    } finally {
      pendingAction.value = null
    }
  }

  async function loadTurn(turnId: string): Promise<TurnDetail> {
    const detail = toTurnDetail(await api.get('/api/v1/runs/{id}/turns/{turn_id}', { path: { id: runId, turn_id: turnId } }))
    turnDetails[turnId] = detail
    return detail
  }

  /** Answers a human turn with `{output}` or `{text}`. A refused answer throws
   *  the ApiError, whose problem carries the violations as `errors`. */
  async function respond(turnId: string, payload: { output: Record<string, unknown> } | { text: string }): Promise<void> {
    await api.post('/api/v1/runs/{id}/turns/{turn_id}/response', { path: { id: runId, turn_id: turnId }, body: payload })
    void refreshTurns()
  }

  /** Records the intervention and returns the event with the kernel's citation check. */
  async function intervene(draft: InterventionDraft): Promise<LedgerEntry> {
    const body = await api.post('/api/v1/runs/{id}/interventions', {
      path: { id: runId },
      body: {
        text: draft.text,
        kind: draft.kind,
        targets: draft.targets,
        addressed_to: draft.addressedTo,
        participant_id: draft.participantId,
        citations: toCitations(draft.citations),
      },
    })
    void refreshLedger()
    return toLedgerEntry(body)
  }

  /** Ask one seat. With `onDraft`, the answer's text arrives as it is written. */
  async function interview(
    req: { participantId: string; question: string; asOf?: number; about?: string; passages?: readonly PassageCitation[] },
    onDraft?: (text: string) => void,
  ): Promise<InterviewAnswer> {
    const body: InterviewBody = {
      participant_id: req.participantId,
      question: req.question,
      ...(req.asOf !== undefined ? { as_of: req.asOf } : {}),
      ...(req.about ? { about: req.about } : {}),
      citations: toCitations(req.passages),
    }
    if (onDraft) {
      try {
        return await streamInterview(api, runId, body, onDraft)
      } catch (cause) {
        if (!noStreamRoute(cause)) throw cause
      }
    }
    return toInterviewAnswer(await api.post('/api/v1/runs/{id}/interviews', { path: { id: runId }, body }))
  }

  return {
    runId,
    run,
    status,
    error,
    feed,
    connection,
    ledger,
    ledgerKnown,
    snapshot,
    snapshotError,
    turnDetails,
    pendingAction,
    actionError,
    runStatus,
    isTerminal,
    criteria,
    participants,
    steps,
    trajectories,
    awaitingHuman,
    landed,
    load,
    connect,
    disconnect,
    attach,
    detach,
    refreshLedger,
    refreshTurns,
    control,
    loadTurn,
    respond,
    intervene,
    interview,
  }
}

/** The store for one run. Options apply only when the store is first created. */
export function useRunStore(runId: string, options: RunStoreOptions = {}) {
  return defineStore(`run:${runId}`, () => runStoreSetup(runId, options))()
}

export type RunStore = ReturnType<typeof useRunStore>
