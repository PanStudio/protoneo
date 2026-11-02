<script setup lang="ts">
// A review's main surface: the paper at full size with the panel's work on it,
// arriving live, and the chair's way into it from any passage.
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { roster } from '../../../kernel/run/display'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import { useSourceStore } from '../../../kernel/stores/source'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import type { Job } from '../api'
import { buildMarks, isPassageEvent, openCruxes, spanCitations } from './layers'
import PaperSurface from './PaperSurface.vue'
import type { FactInputs } from './passage'
import { usePaperAnalysis, useSubmission } from './useFacts'
import { useDeskLayers } from './useLayers'

const props = defineProps<{ job: Job; run: RunStore; focusSpan?: string | null }>()

const LAYERS = ['panel', 'checks', 'cruxes', 'compliance', 'objects', 'graph']
const FRESH_MS = 4000
const TABS = [
  { id: 'panel', label: 'Panel' },
  { id: 'ask', label: 'Ask' },
]

const sourceId = computed(() => props.job.sourceIds[0] ?? null)
const source = computed(() => (sourceId.value ? useSourceStore(sourceId.value) : null))
const { submission } = useSubmission(() => props.job.submissionId || null)
const { analysis, error: analysisError } = usePaperAnalysis(sourceId)
const compliance = computed(() => submission.value?.compliance ?? null)

const who = computed(() => roster(props.run.participants))
const titles = computed(() => new Map(props.run.criteria.map((c) => [c.criterionId, c.title])))
const cruxes = computed(() => (sourceId.value ? openCruxes(props.run.ledger, props.run.snapshot, sourceId.value, (id) => titles.value.get(id) ?? id) : []))

const fresh = reactive(new Set<string>())
const marks = computed(() =>
  sourceId.value
    ? buildMarks({
        sourceId: sourceId.value,
        ledger: props.run.ledger,
        who: who.value,
        cruxes: cruxes.value,
        compliance: compliance.value,
        objects: source.value?.structure.objects ?? [],
        analysis: analysis.value,
        fresh,
      })
    : [],
)
const panelSpoken = computed(() => marks.value.some((m) => m.layer === 'panel'))
const { layers, toggle } = useDeskLayers(LAYERS, marks, panelSpoken)
const inputs = computed<FactInputs>(() => ({
  sourceId: sourceId.value ?? '',
  ledger: props.run.ledger,
  cruxes: cruxes.value,
  snapshot: props.run.snapshot,
  criteria: props.run.criteria,
  analysis: analysis.value,
  compliance: compliance.value,
}))

const root = ref<HTMLElement | null>(null)
const paper = ref<InstanceType<typeof PaperSurface> | null>(null)
const notice = ref<{ spanId: string; page: number | null } | null>(null)
const seen = new Set<string>()
let baseline = false
const timers = new Set<ReturnType<typeof setTimeout>>()

function scrollParent(el: HTMLElement): HTMLElement | null {
  for (let p = el.parentElement; p; p = p.parentElement) {
    if (/(auto|scroll)/.test(getComputedStyle(p).overflowY)) return p
  }
  return null
}

function inView(el: HTMLElement): boolean {
  const view = scrollParent(el)
  if (!view) return false
  const a = el.getBoundingClientRect()
  const b = view.getBoundingClientRect()
  return a.height > 0 && a.bottom > b.top && a.top < b.bottom
}

// A new mark out of view gets a pointer, never a scroll: the reader's place is theirs.
async function announce(event: LedgerEntry): Promise<void> {
  const citation = sourceId.value ? spanCitations(event, sourceId.value)[0] : null
  if (!citation) return
  await nextTick()
  const page = source.value?.spans.find((s) => s.spanId === citation.spanId)?.locator.page ?? null
  const el =
    root.value?.querySelector<HTMLElement>(`[data-gutter-span="${CSS.escape(citation.spanId)}"]`) ??
    root.value?.querySelector<HTMLElement>(`[data-page="${page}"]`)
  if (el && inView(el)) return
  notice.value = { spanId: citation.spanId, page }
}

function arrive(event: LedgerEntry): void {
  fresh.add(event.eventId)
  const timer = setTimeout(() => {
    timers.delete(timer)
    fresh.delete(event.eventId)
  }, FRESH_MS)
  timers.add(timer)
  void announce(event)
}

watch(
  () => props.run.ledger,
  (ledger) => {
    const added = ledger.filter((e) => !seen.has(e.eventId))
    for (const e of added) seen.add(e.eventId)
    if (baseline) added.filter(isPassageEvent).forEach(arrive)
    baseline = true
  },
  { immediate: props.run.ledger.length > 0 },
)
onBeforeUnmount(() => timers.forEach(clearTimeout))

function followNotice(): void {
  if (notice.value) paper.value?.showSpan(notice.value.spanId)
  notice.value = null
}
</script>

<template>
  <div ref="root" class="desk">
    <PEmpty v-if="!sourceId" title="This review has no source" icon="document" />
    <PaperSurface
      v-else
      ref="paper"
      :source-id="sourceId"
      :layers="layers"
      :marks="marks"
      :inputs="inputs"
      :analysis="analysis"
      :analysis-error="analysisError"
      :who="who"
      :focus-span-id="focusSpan"
      :tabs="TABS"
      actions
      :closed="run.isTerminal"
      @toggle-layer="toggle"
    >
      <template v-if="notice" #toolbar>
        <PButton class="notice" variant="ghost" icon="right" @click="followNotice">New on {{ notice.page === null ? 'the paper' : `page ${notice.page}` }}</PButton>
      </template>
    </PaperSurface>
  </div>
</template>

<style scoped>
.desk {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 560px;
  min-width: 0;
}

.notice {
  color: var(--pn-accent);
}
</style>
