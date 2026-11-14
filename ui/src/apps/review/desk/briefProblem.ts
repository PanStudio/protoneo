// The brief's first part, the problem the paper sets out to solve: a standing
// question to the reader, asked once per paper and kept with it, so it is
// computed once and checked like any answer. A sentence whose quote the paper
// does not hold is left out and counted.
import { computed, watch } from 'vue'
import { useReaderStore } from '../../../kernel/reading/reader'
import type { BriefLine } from './brief'

export const PROBLEM_TOPIC = 'brief: the problem'
export const PROBLEM_QUESTION =
  'What problem does this paper set out to solve, and why do existing approaches fall short? Answer in at most three short sentences.'

// Asked at most once per paper in a page's life; a failed answer waits for the reader to ask again.
const asked = new Set<string>()

export function useBriefProblem(sourceId: () => string, shown: () => boolean, pageOf: (spanId: string) => number | null) {
  const store = computed(() => useReaderStore(sourceId(), null, PROBLEM_TOPIC))
  const last = computed(() => store.value.current?.exchanges.at(-1) ?? null)
  const settled = computed(() => store.value.status === 'ready' || store.value.status === 'unavailable' || store.value.status === 'error')

  watch(() => [shown(), store.value] as const, ([on, s]) => on && void s.load(), { immediate: true })
  watch(
    () => [shown(), store.value.status, last.value, store.value.live] as const,
    ([on, status, exchange, live]) => {
      if (!on || status !== 'ready' || exchange || live || asked.has(sourceId())) return
      asked.add(sourceId())
      void store.value.ask(PROBLEM_QUESTION, null)
    },
    { immediate: true },
  )

  const paragraphs = computed(() => (last.value?.status === 'complete' ? (last.value.answer?.paragraphs ?? []) : []))
  const lines = computed<BriefLine[]>(() =>
    paragraphs.value.flatMap((p, i) => {
      const cite = p.citations.find((c) => c.status === 'verified' && c.span_id)
      if (!cite?.span_id) return []
      return [{ nodeId: `problem:${i}`, head: p.text.trim(), detail: null, spanId: cite.span_id, quote: cite.quote, page: pageOf(cite.span_id), versus: null, unstated: [] }]
    }),
  )
  const left = computed(() => paragraphs.value.length - lines.value.length)

  function again(): void {
    void store.value.ask(PROBLEM_QUESTION, null)
  }

  return { store, last, settled, lines, left, again }
}
