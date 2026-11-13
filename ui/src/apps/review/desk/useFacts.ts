// What a desk reads beyond the run: the paper's analysis, followed until it
// settles, and the submission with its compliance result, followed until that lands.
import { onBeforeUnmount, ref, shallowRef, toValue, watch, type MaybeRefOrGetter } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { useIntakeStore, type SubmissionView } from '../intake/submissions'
import type { PaperAnalysis } from '../api'
import { useReviewStore } from '../store'

const POLL_MS = 2000

function message(cause: unknown): string {
  if (!(cause instanceof ApiError)) throw cause
  return cause.detail ?? cause.message
}

/** Calls `step` for each new key and again while it returns true, until the key changes or the owner unmounts. */
function follow<K>(key: () => K, step: (key: K, current: () => boolean) => Promise<boolean>): void {
  let generation = 0
  let timer: ReturnType<typeof setTimeout> | null = null
  const stop = () => {
    generation++
    if (timer) clearTimeout(timer)
  }
  const tick = async (k: K, mine: number) => {
    const again = await step(k, () => mine === generation)
    if (again && mine === generation) timer = setTimeout(() => void tick(k, mine), POLL_MS)
  }
  watch(
    key,
    (k) => {
      stop()
      void tick(k, generation)
    },
    { immediate: true },
  )
  onBeforeUnmount(stop)
}

export function useSubmission(submissionId: MaybeRefOrGetter<string | null>) {
  const intake = useIntakeStore()
  const submission = shallowRef<SubmissionView | null>(null)
  const error = ref<string | null>(null)
  const missing = ref(false)
  follow(
    () => toValue(submissionId),
    async (id, current) => {
      if (!id) return false
      try {
        const view = await intake.get(id)
        if (!current()) return false
        submission.value = view
        error.value = null
        missing.value = false
        return !view.compliance && view.sources.every((s) => s.status !== 'failed')
      } catch (cause) {
        if (!current()) return false
        error.value = message(cause)
        missing.value = (cause as ApiError).status === 404
        return false
      }
    },
  )
  return { submission, error, missing }
}

export function usePaperAnalysis(sourceId: MaybeRefOrGetter<string | null>) {
  const review = useReviewStore()
  const analysis = shallowRef<PaperAnalysis | null>(null)
  const error = ref<string | null>(null)
  follow(
    () => toValue(sourceId),
    async (id, current) => {
      if (!id) return false
      try {
        const found = await review.analysis(id)
        if (!current()) return false
        analysis.value = found
        error.value = null
        return found.status === 'waiting' || found.status === 'running'
      } catch (cause) {
        if (current()) error.value = message(cause)
        return false
      }
    },
  )
  return { analysis, error }
}
