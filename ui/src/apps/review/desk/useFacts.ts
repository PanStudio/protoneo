// What a desk reads beyond the run: the paper's analysis, followed until it
// settles, and the submission with its compliance result, followed until that lands.
import { onScopeDispose, ref, shallowRef, toValue, watch, type MaybeRefOrGetter } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { useOnReconnect } from '../../../kernel/stores/connection'
import { useIntakeStore, type SubmissionView } from '../intake/submissions'
import type { PaperAnalysis } from '../api'
import { useReviewStore } from '../store'

const POLL_MS = 2000
const RETRY_MAX_MS = 60_000

function message(cause: unknown): string {
  if (!(cause instanceof ApiError)) throw cause
  return cause.detail ?? cause.message
}

/** The reason a read failed, and that it will be tried again when it may pass. */
function said(cause: unknown): string {
  const reason = message(cause)
  return passing(cause) ? `${reason.replace(/[.\s]+$/, '')}. Trying again on its own.` : reason
}

/** Whether a failed read may pass if tried again: no connection, too busy, or the server's own fault. */
export function passing(cause: unknown): boolean {
  return cause instanceof ApiError && (cause.status === 0 || cause.status === 429 || cause.status >= 500)
}

/** The wait before the next try after `misses` failed reads in a row: doubling from POLL_MS, capped at RETRY_MAX_MS. */
export function backoff(misses: number): number {
  return Math.min(RETRY_MAX_MS, POLL_MS * 2 ** Math.max(0, misses - 1))
}

/**
 * Calls `step` for each new key until the key changes or the owner unmounts: again in POLL_MS while it
 * answers 'poll', again after a growing wait while it answers 'retry', never after 'done'. Returns a call that
 * starts over on the current key at once.
 */
function follow<K>(key: () => K, step: (key: K, current: () => boolean) => Promise<'poll' | 'retry' | 'done'>): () => void {
  let generation = 0
  let timer: ReturnType<typeof setTimeout> | null = null
  const stop = () => {
    generation++
    if (timer) clearTimeout(timer)
  }
  const tick = async (k: K, mine: number, misses: number) => {
    const next = await step(k, () => mine === generation)
    if (next === 'done' || mine !== generation) return
    const missed = next === 'retry' ? misses + 1 : 0
    timer = setTimeout(() => void tick(k, mine, missed), missed ? backoff(missed) : POLL_MS)
  }
  const start = (k: K) => {
    stop()
    void tick(k, generation, 0)
  }
  watch(key, start, { immediate: true })
  onScopeDispose(stop)
  return () => start(key())
}

export function useSubmission(submissionId: MaybeRefOrGetter<string | null>) {
  const intake = useIntakeStore()
  const submission = shallowRef<SubmissionView | null>(null)
  const error = ref<string | null>(null)
  const missing = ref(false)
  const again = follow(
    () => toValue(submissionId),
    async (id, current) => {
      if (!id) return 'done'
      try {
        const view = await intake.get(id)
        if (!current()) return 'done'
        submission.value = view
        error.value = null
        missing.value = false
        return !view.compliance && view.sources.every((s) => s.status !== 'failed') ? 'poll' : 'done'
      } catch (cause) {
        if (!current()) return 'done'
        error.value = said(cause)
        missing.value = (cause as ApiError).status === 404
        return passing(cause) ? 'retry' : 'done'
      }
    },
  )
  useOnReconnect(() => error.value && again())
  return { submission, error, missing, retry: again }
}

export function usePaperAnalysis(sourceId: MaybeRefOrGetter<string | null>) {
  const review = useReviewStore()
  const analysis = shallowRef<PaperAnalysis | null>(null)
  const error = ref<string | null>(null)
  const again = follow(
    () => toValue(sourceId),
    async (id, current) => {
      if (!id) return 'done'
      try {
        const found = await review.analysis(id)
        if (!current()) return 'done'
        analysis.value = found
        error.value = null
        return found.status === 'waiting' || found.status === 'running' ? 'poll' : 'done'
      } catch (cause) {
        if (!current()) return 'done'
        error.value = said(cause)
        return passing(cause) ? 'retry' : 'done'
      }
    },
  )
  useOnReconnect(() => error.value && again())
  return { analysis, error }
}
