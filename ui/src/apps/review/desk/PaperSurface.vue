<script setup lang="ts">
// The paper as a desk: the reading room with the analysis in its navigator and
// the passage panel in its Passage tab. It owns the facts on what the reader has
// in hand; the review and the pre-launch page differ only in marks and extra tabs.
import { computed, defineAsyncComponent, provide, ref, shallowRef, watch } from 'vue'
import PassageAids from '../../../kernel/reading/PassageAids.vue'
import ReadingRoom from '../../../kernel/reading/ReadingRoom.vue'
import { ASK_LEADS } from '../../../kernel/reading/leads'
import { useReaderStore } from '../../../kernel/reading/reader'
import { RELIED_ON } from '../../../kernel/reading/relied'
import type { RoomTab } from '../../../kernel/reading/RoomTabs.vue'
import type { Roster } from '../../../kernel/run/display'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { ObjectEntry, ReferenceEntry } from '../../../kernel/source/adapters'
import type { PassageSelection, SourceLayer, SpanMark } from '../../../kernel/source/layers'
import { useSourceStore } from '../../../kernel/stores/source'
import PConnector from '../../../kernel/ui/PConnector.vue'
import AnalysisNav from './AnalysisNav.vue'
import { PROBLEM_TOPIC } from './briefProblem'
import { deskLeads } from './askLeads'
import { useClaimsMap } from './claimsAid'
// In hand the moment a figure is: loaded later, it would push the passage's actions down.
import ObjectReader from './ObjectReader.vue'
import type { AnalysisNode, PaperAnalysis } from './layers'
import PassagePanel, { type ComposeKind } from './PassagePanel.vue'
import { passageFacts, type FactInputs } from './passage'

const props = defineProps<{
  sourceId: string
  layers: readonly SourceLayer[]
  marks: readonly SpanMark[]
  inputs: FactInputs
  analysis: PaperAnalysis | null
  analysisError: string | null
  who: Roster | null
  /** The model behind each seat, so the passage panel can sign what a machine wrote. */
  models?: ReadonlyMap<string, string | null>
  focusSpanId?: string | null
  /** The words of the citation that opened the focused span, painted on its page. */
  focusQuote?: string | null
  /** The review's run: questions asked of the paper may also cite its record. */
  runId?: string | null
  /** The title the paper was submitted under, so the brief can say when its PDF says otherwise. */
  submitted?: string | null
  actions?: boolean
  closed?: boolean
  composing?: boolean
  /** Tabs after the room's own, each filled by a slot of the same id. */
  tabs?: readonly RoomTab[]
  /** The run's record is in: what the panel did with a passage is set once, never pushed down as it arrives. */
  landed?: boolean
}>()
const emit = defineEmits<{
  'toggle-layer': [id: string]
  compose: [kind: ComposeKind, target: LedgerEntry | null]
  passage: [selection: PassageSelection | null]
  /** An answer about the paper cited an event of the run's record. */
  event: [eventId: string]
}>()

const STORAGE = 'protoneo.review.desk'
// The paper's own views that the app reads for you, ahead of the passage: what to know before the pages.
const LEAD: readonly RoomTab[] = [
  { id: 'brief', label: 'Paper brief', short: 'Brief' },
  { id: 'claims', label: 'Claims map', short: 'Claims' },
]
const BriefPanel = defineAsyncComponent(() => import('./BriefPanel.vue'))
const ClaimsPanel = defineAsyncComponent(() => import('./ClaimsPanel.vue'))

const store = computed(() => useSourceStore(props.sourceId))
const room = ref<InstanceType<typeof ReadingRoom> | null>(null)
const passage = shallowRef<PassageSelection | null>(null)
const object = shallowRef<ObjectEntry | null>(null)
const reference = shallowRef<ReferenceEntry | null>(null)
const node = shallowRef<AnalysisNode | null>(null)
// A link to a passage opens on it; otherwise the paper opens on its brief.
const tab = ref(props.focusSpanId ? 'passage' : 'brief')
// The brief's standing question is read beside the room's own reads, in one
// request, rather than once the brief's code has loaded.
watch(() => [props.sourceId, tab.value === 'brief'] as const, ([id, on]) => on && void useReaderStore(id, null, PROBLEM_TOPIC).load(), { immediate: true })
type Steps = { step: (direction: 1 | -1) => boolean }
const brief = ref<Steps | null>(null)
const claims = ref<(Steps & { reveal: (nodeId: string) => void }) | null>(null)
const steps = {
  brief: (direction: 1 | -1) => brief.value?.step(direction) ?? false,
  claims: (direction: 1 | -1) => claims.value?.step(direction) ?? false,
}
const frame = ref<HTMLElement | null>(null)
// The span of the mark the reader clicked: the connector runs from it to the passage it opened.
const origin = shallowRef<HTMLElement | null>(null)

const facts = computed(() => passageFacts(passage.value?.spanIds ?? [], props.inputs))
// What the review rests on, the panel's citations and the claims' evidence, so the reading log can say which is unread.
provide(
  RELIED_ON,
  computed(() => {
    const n = new Map<string, number>()
    const add = (id: string | null | undefined) => id && n.set(id, (n.get(id) ?? 0) + 1)
    for (const e of props.inputs.ledger) if (e.valid !== false) for (const c of e.citations) add(c.spanId)
    for (const node of props.analysis?.nodes ?? []) for (const c of node.citations) add(c.span_id)
    return n
  }),
)
const spans = computed(() => store.value.spans)
const passageText = computed(() => {
  const p = passage.value
  if (!p || p.quote) return p?.quote ?? ''
  const ids = new Set(p.spanIds)
  return spans.value.filter((s) => ids.has(s.spanId)).map((s) => s.text).join(' ')
})

// A figure or table clicked on the page is in hand as itself, unless words of it were picked.
const objectAt = computed(() => {
  const at = new Map<string, ObjectEntry>()
  for (const o of store.value.structure.objects)
    if (o.kind !== 'equation') for (const id of [o.span_id, o.caption_span_id, ...o.caption_span_ids]) if (id && !at.has(id)) at.set(id, o)
  return at
})
const inHand = computed(() => object.value ?? (passage.value && !passage.value.quote ? (objectAt.value.get(passage.value.spanIds[0] ?? '') ?? null) : null))
const reading = computed(() => tab.value === 'passage' && (inHand.value?.kind === 'figure' || inHand.value?.kind === 'table'))

const claimsMap = useClaimsMap({
  sourceId: () => props.sourceId,
  analysis: () => props.analysis,
  spans: () => spans.value,
  objects: () => store.value.structure.objects,
  outline: () => store.value.structure.outline,
  title: () => store.value.source?.title ?? null,
  ledger: () => props.inputs.ledger,
  cruxes: () => props.inputs.cruxes,
  wanted: () => tab.value === 'claims' || tab.value === 'ask' || reading.value,
})
const pageOf = computed(() => new Map(spans.value.map((s) => [s.spanId, s.locator.page ?? null])))
provide(ASK_LEADS, computed(() => deskLeads({ map: claimsMap.map.value, cruxes: props.inputs.cruxes, pageOf: (id) => pageOf.value.get(id) ?? null })))
// A claim named elsewhere opens in the map once the map is there to open it.
const revealing = ref<string | null>(null)
watch([claims, revealing], ([panel, nodeId]) => {
  if (!panel || !nodeId) return
  panel.reveal(nodeId)
  revealing.value = null
})

// Whatever put a new passage in hand, an object, reference or analysis item
// stays beside it only while it is about that passage.
watch(passage, (next) => {
  origin.value = null
  const at = next?.spanIds[0] ?? null
  if (object.value && (object.value.span_id ?? object.value.caption_span_id) !== at) object.value = null
  if (reference.value && reference.value.span_id !== at) reference.value = null
  if (node.value && node.value.citations[0]?.span_id !== at) node.value = null
  emit('passage', next)
})

function onMark(mark: SpanMark): void {
  tab.value = 'passage'
  // The span's highlight renders a moment after the click. The line leaves from its rule
  // in the page's margin, so it never crosses the other column's words.
  setTimeout(() => {
    const id = CSS.escape(mark.spanId)
    const from = frame.value?.querySelector<HTMLElement>(`[data-side="${id}"]`) ?? frame.value?.querySelector<HTMLElement>(`.focused[data-span-id="${id}"]`)
    if (passage.value?.spanIds[0] === mark.spanId) origin.value = from ?? null
  }, 150)
}

function onObject(entry: ObjectEntry | null): void {
  object.value = entry
  if (entry) tab.value = 'passage'
}

function onReference(entry: ReferenceEntry | null): void {
  reference.value = entry
  if (entry) tab.value = 'passage'
}

/** Moves the page to a span and puts it in hand, as a click on it would; a citation's words are painted too. */
function showSpan(spanId: string, quote: string | null = null): void {
  tab.value = 'passage'
  room.value?.showSpan(spanId, quote)
}

function pickNode(next: AnalysisNode): void {
  const spanId = next.citations[0]?.span_id ?? null
  node.value = next
  tab.value = 'passage'
  if (spanId) room.value?.showSpan(spanId, next.citations[0]?.quote ?? null)
  else passage.value = null
}

// The room is watched too: a source already loaded is ready before the room mounts.
watch(
  () => [props.focusSpanId, props.focusQuote ?? null, store.value.status, room.value] as const,
  ([spanId, quote, status, mounted], was) => {
    if (!spanId || status !== 'ready' || !mounted) return
    if (quote || passage.value?.spanIds[0] !== spanId || !was?.[3]) showSpan(spanId, quote)
  },
  { immediate: true },
)

/** Opens a tab of the side pane; on a phone that pane is itself a tab, so it comes forward too. */
function showTab(id: string): void {
  if (room.value) room.value.show(id)
  else tab.value = id
}

function showClaim(nodeId: string): void {
  showTab('claims')
  revealing.value = nodeId
}

defineExpose({ showSpan, showTab })
</script>

<template>
  <div ref="frame" class="frame">
    <ReadingRoom
      ref="room"
      v-model:tab="tab"
      v-model:passage="passage"
      :source-id="sourceId"
      :layers="layers"
      :marks="marks"
      :focus-span-id="focusSpanId ?? null"
      :storage-key="STORAGE"
      :run-id="runId ?? null"
      :sendable="!closed"
      :tabs="tabs ?? []"
      tabs-label="Panel"
      :lead-tabs="LEAD"
      :steps="steps"
      @mark-click="onMark"
      @object="onObject"
      @reference="onReference"
      @toggle-layer="emit('toggle-layer', $event)"
      @event="emit('event', $event)"
    >
      <template v-if="$slots.toolbar" #toolbar><slot name="toolbar" /></template>
      <template #navigator-extra>
        <AnalysisNav :analysis="analysis" :error="analysisError" :active="node" :storage-key="`${STORAGE}:analysis`" @node="pickNode" />
      </template>
      <template #passage>
        <PassagePanel
          v-if="landed !== false"
          :passage="passage"
          :object="inHand"
          :reference="reference"
          :node="node"
          :facts="facts"
          :analysis="analysis"
          :spans="spans"
          :figure-url="store.figureUrl"
          :who="who"
          :models="models"
          :actions="!!actions"
          :closed="!!closed"
          :composing="!!composing"
          :title="store.source?.title ?? null"
          :outline="store.structure.outline"
          @compose="(kind, target) => emit('compose', kind, target)"
          @node="pickNode"
          @span="(id: string, quote?: string | null) => showSpan(id, quote ?? null)"
        >
          <template #composer><slot name="composer" /></template>
          <template #aids>
            <PassageAids :text="passageText" :source-id="sourceId" @reference="(e) => room?.goReference(e)" @span="(id, quote) => showSpan(id, quote)" />
          </template>
          <template #object>
            <ObjectReader
              v-if="inHand"
              :object="inHand"
              :spans="spans"
              :figure-url="store.figureUrl"
              :map="claimsMap.map.value"
              @span="(id: string, quote: string | null) => showSpan(id, quote)"
              @claim="showClaim"
            >
              <template #aids="{ text }">
                <PassageAids :text="text" :source-id="sourceId" @reference="(e) => room?.goReference(e)" @span="(id, quote) => showSpan(id, quote)" />
              </template>
            </ObjectReader>
          </template>
        </PassagePanel>
      </template>
      <template #brief>
        <BriefPanel
          ref="brief"
          :source-id="sourceId"
          :analysis="analysis"
          :analysis-error="analysisError"
          :spans="spans"
          :submitted="submitted"
          :held="passage?.spanIds[0] ?? null"
          :shown="tab === 'brief'"
          @span="(id: string, quote: string) => room?.showSpan(id, quote)"
          @ask="showTab('ask')"
        />
      </template>
      <template #claims>
        <ClaimsPanel
          ref="claims"
          :analysis="analysis"
          :analysis-error="analysisError"
          :map="claimsMap.map.value"
          :map-error="claimsMap.error.value"
          :who="who"
          :held="passage?.spanIds[0] ?? null"
          @span="(id: string, quote: string | null) => room?.showSpan(id, quote)"
          @ask="showTab('ask')"
        />
      </template>
      <template v-for="t in tabs ?? []" :key="t.id" #[t.id]><slot :name="t.id" :passage="passage" /></template>
    </ReadingRoom>
    <PConnector :container="frame" :from="tab === 'passage' ? origin : null" :to-selector="origin ? '.passage-panel' : null" />
  </div>
</template>

<style scoped>
.frame {
  position: relative;
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
}
</style>
