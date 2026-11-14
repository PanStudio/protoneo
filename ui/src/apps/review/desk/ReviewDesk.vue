<script setup lang="ts">
// A review's main surface: the paper at full size with the panel's work on it,
// arriving live, and the chair's way into it from any passage.
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import { roster } from '../../../kernel/run/display'
import InterviewPanel from '../../../kernel/run/InterviewPanel.vue'
import type { CitationSelection, LedgerEntry } from '../../../kernel/run/adapters'
import type { PassageSelection } from '../../../kernel/source/layers'
import { descriptionText } from '../../../kernel/source/navigator'
import { useSourceStore } from '../../../kernel/stores/source'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import type { Job } from '../api'
import ChairComposer from '../chair/ChairComposer.vue'
import CruxDeck from './CruxDeck.vue'
import PanelLive from '../chair/PanelLive.vue'
import { buildMarks, isPassageEvent, openCruxes, settledCruxes, spanCitations } from './layers'
import type { ComposeKind } from './PassagePanel.vue'
import PaperSurface from './PaperSurface.vue'
import type { FactInputs } from './passage'
import { usePaperAnalysis, useSubmission } from './useFacts'
import { useDeskLayers } from './useLayers'

const props = defineProps<{ job: Job; run: RunStore; focusSpan?: string | null; focusQuote?: string | null; evidence?: string | null }>()
const record = useRecord()

const LAYERS = ['panel', 'checks', 'cruxes', 'compliance', 'objects', 'graph']
const FRESH_MS = 4000
const NOTICE_MS = 20000

const sourceId = computed(() => props.job.sourceIds[0] ?? null)
const source = computed(() => (sourceId.value ? useSourceStore(sourceId.value) : null))
const { submission } = useSubmission(() => props.job.submissionId || null)
const { analysis, error: analysisError } = usePaperAnalysis(sourceId)
const compliance = computed(() => submission.value?.compliance ?? null)

const who = computed(() => roster(props.run.participants))
const models = computed(() => new Map(props.run.participants.map((p) => [p.participantId, p.model])))
const titles = computed(() => new Map(props.run.criteria.map((c) => [c.criterionId, c.title])))
const cruxes = computed(() => (sourceId.value ? openCruxes(props.run.ledger, props.run.snapshot, sourceId.value, (id) => titles.value.get(id) ?? id) : []))
const settled = computed(() => (sourceId.value ? settledCruxes(props.run.ledger, sourceId.value) : []))

const tabs = computed(() => [
  { id: 'cruxes', label: 'Cruxes', count: cruxes.value.length || null },
  { id: 'seats', label: 'Seats' },
  { id: 'panel', label: 'Ask the panel', short: 'Ask' },
])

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

const held = shallowRef<PassageSelection | null>(null)
const root = ref<HTMLElement | null>(null)
const paper = ref<InstanceType<typeof PaperSurface> | null>(null)
const notice = ref<{ spanId: string; quote: string; page: number | null } | null>(null)
const seen = new Set<string>()
let baseline = false
const timers = new Set<ReturnType<typeof setTimeout>>()
let noticeTimer: ReturnType<typeof setTimeout> | null = null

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
  notice.value = { spanId: citation.spanId, quote: citation.quote, page }
  if (noticeTimer) clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => (notice.value = null), NOTICE_MS)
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
onBeforeUnmount(() => {
  timers.forEach(clearTimeout)
  if (noticeTimer) clearTimeout(noticeTimer)
})

// A gate asks the chair to check the cruxes, so it opens on them unless the
// chair has a passage in hand.
const gateId = computed(() => props.run.awaitingHuman.find((t) => t.phase === 'gate')?.turnId ?? null)
watch(gateId, (id) => {
  if (id && cruxes.value.length && !held.value) paper.value?.showTab('cruxes')
})
// Links from before the reading room name the panel's tab 'ask'.
watch(
  () => [props.evidence === 'ask' ? 'panel' : props.evidence, paper.value] as const,
  ([id, surface]) => id && surface && (id === 'notes' || tabs.value.some((t) => t.id === id)) && surface.showTab(id),
  { immediate: true },
)

function followNotice(): void {
  if (notice.value) paper.value?.showSpan(notice.value.spanId, notice.value.quote || null)
  notice.value = null
}

const composing = shallowRef<{ kind: ComposeKind; target: LedgerEntry | null } | null>(null)

// A clicked span has no dragged words, so its own text is the quote. The kernel
// checks that like any other, and without one the chair's item would carry no citation.
const passage = computed<PassageSelection | null>(() => {
  const now = held.value
  if (!now || now.quote) return now
  const span = source.value?.spans.find((s) => s.spanId === now.spanIds[0]) ?? null
  const text = descriptionText(span).replace(/^#+\s+/, '')
  return { ...now, quote: text || null }
})

function onPassage(next: PassageSelection | null): void {
  held.value = next
  // A challenge disputes one claim, so it does not carry over to another passage.
  if (composing.value?.target) composing.value = null
}

function focusEvent(event: LedgerEntry): void {
  const citation = sourceId.value ? spanCitations(event, sourceId.value)[0] : null
  if (citation) paper.value?.showSpan(citation.spanId, citation.quote || null)
}

function openCitation(selection: CitationSelection): void {
  ground(selection.citation.spanId, selection.citation.quote || null)
}

/** Opens a citation on the paper: its span in hand, its words painted where the page has them. */
function ground(spanId: string | null | undefined, quote: string | null): void {
  if (spanId) paper.value?.showSpan(spanId, quote)
}
defineExpose({ ground })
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
      :landed="run.landed"
      :analysis="analysis"
      :analysis-error="analysisError"
      :who="who"
      :models="models"
      :focus-span-id="focusSpan"
      :focus-quote="focusQuote ?? null"
      :run-id="job.runId"
      :submitted="job.title"
      :tabs="tabs"
      actions
      :closed="run.isTerminal"
      :composing="!!composing"
      @toggle-layer="toggle"
      @passage="onPassage"
      @compose="(kind, target) => (composing = { kind, target })"
      @event="record?.openEvent?.($event)"
    >
      <template v-if="notice" #toolbar>
        <PButton class="notice" variant="ghost" icon-right="right" @click="followNotice"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />A seat cited {{ notice.page === null ? 'the paper' : `page ${notice.page}` }}</PButton>
      </template>
      <template #composer>
        <ChairComposer
          v-if="composing"
          :key="`${composing.kind}:${composing.target?.eventId ?? ''}`"
          :run="run"
          :passage="passage"
          :target="composing.target"
          :kind="composing.kind"
          @cancel="composing = null"
        />
      </template>
      <template #seats><PanelLive :run="run" @focus-event="focusEvent" /></template>
      <template #cruxes><CruxDeck :inputs="inputs" :settled="settled" :who="who" :closed="run.isTerminal" @span="paper?.showSpan($event)" /></template>
      <template #panel>
        <div class="ask">
          <ChairComposer :run="run" :passage="passage" :target="null" kind="question" :threaded="run.isTerminal" @cancel="paper?.showTab('passage')" />
          <InterviewPanel v-if="run.isTerminal" :run-id="job.runId" :compose="false" @citation="openCitation" />
        </div>
      </template>
    </PaperSurface>
  </div>
</template>

<style scoped>
.desk {
  flex: 1;
  display: flex;
  flex-direction: column;
  /* The room fills the screen under the header down to a laptop's short one,
     so the side's composer stays in view; only below this does the page scroll. */
  min-height: 400px;
  min-width: 0;
}

.notice {
  gap: var(--pn-space-2);
  color: var(--pn-text-muted);
  animation: pn-rise var(--pn-dur-3) var(--pn-ease-out) both;
}

.ask {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}
</style>
