<script setup lang="ts">
// The paper as a desk: the kernel surface with the analysis in its navigator and
// the passage panel in its inspector. It owns what the reader has in hand; the
// review and the pre-launch page differ only in their marks and extra tabs.
import { computed, ref, shallowRef, watch } from 'vue'
import type { Roster } from '../../../kernel/run/display'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { ObjectEntry, ReferenceEntry } from '../../../kernel/source/adapters'
import type { PassageSelection, SourceLayer, SpanMark } from '../../../kernel/source/layers'
import SourceSurface from '../../../kernel/source/SourceSurface.vue'
import { useSourceStore } from '../../../kernel/stores/source'
import PConnector from '../../../kernel/ui/PConnector.vue'
import PTabs from '../../../kernel/ui/PTabs.vue'
import AnalysisNav from './AnalysisNav.vue'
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
  focusSpanId?: string | null
  actions?: boolean
  closed?: boolean
  composing?: boolean
  /** Tabs beside Passage, each filled by a slot of the same id. */
  tabs?: readonly { id: string; label: string }[]
}>()
const emit = defineEmits<{
  'toggle-layer': [id: string]
  compose: [kind: ComposeKind, target: LedgerEntry | null]
  passage: [selection: PassageSelection | null]
}>()

const STORAGE = 'protoneo.review.desk'

const store = computed(() => useSourceStore(props.sourceId))
const surface = ref<InstanceType<typeof SourceSurface> | null>(null)
const passage = shallowRef<PassageSelection | null>(null)
const object = shallowRef<ObjectEntry | null>(null)
const reference = shallowRef<ReferenceEntry | null>(null)
const node = shallowRef<AnalysisNode | null>(null)
const tab = ref('passage')
const top = ref<HTMLElement | null>(null)
const frame = ref<HTMLElement | null>(null)
// The span of the mark the reader clicked: the connector runs from it to the passage it opened.
const origin = shallowRef<HTMLElement | null>(null)

const tabList = computed(() => [{ id: 'passage', label: 'Passage' }, ...(props.tabs ?? [])])
const facts = computed(() => passageFacts(passage.value?.spanIds ?? [], props.inputs))
const spans = computed(() => store.value.spans)

function pageOf(spanId: string): number | null {
  return spans.value.find((s) => s.spanId === spanId)?.locator.page ?? null
}

function hold(next: PassageSelection | null): void {
  origin.value = null
  passage.value = next
  emit('passage', next)
}

function onSelect(next: PassageSelection): void {
  node.value = null
  hold(next)
  tab.value = 'passage'
}

function onMark(mark: SpanMark): void {
  node.value = null
  hold({ spanIds: [mark.spanId], quote: null, page: pageOf(mark.spanId) })
  tab.value = 'passage'
  // The span's highlight renders a moment after the click; the line starts at its last line.
  setTimeout(() => {
    const lines = frame.value?.querySelectorAll<HTMLElement>(`.focused[data-span-id="${CSS.escape(mark.spanId)}"]`)
    if (passage.value?.spanIds[0] === mark.spanId) origin.value = lines?.length ? lines[0]! : null
  }, 150)
}

function onObject(entry: ObjectEntry | null): void {
  object.value = entry
  if (!entry) return
  const spanId = entry.span_id ?? entry.caption_span_id
  node.value = null
  hold(spanId ? { spanIds: [spanId], quote: null, page: entry.page ?? pageOf(spanId) } : null)
  tab.value = 'passage'
}

function onReference(entry: ReferenceEntry | null): void {
  reference.value = entry
  if (!entry) return
  node.value = null
  hold({ spanIds: [entry.span_id], quote: null, page: pageOf(entry.span_id) })
  tab.value = 'passage'
}

/** Moves the page to a span and puts it in hand, as a click on it would. */
function showSpan(spanId: string): void {
  object.value = null
  reference.value = null
  node.value = null
  hold({ spanIds: [spanId], quote: null, page: pageOf(spanId) })
  tab.value = 'passage'
  surface.value?.reveal(spanId)
}

function pickNode(next: AnalysisNode): void {
  const spanId = next.citations[0]?.span_id ?? null
  object.value = null
  reference.value = null
  node.value = next
  hold(spanId ? { spanIds: [spanId], quote: next.citations[0]?.quote ?? null, page: next.page ?? pageOf(spanId) } : null)
  tab.value = 'passage'
  if (spanId) surface.value?.reveal(spanId)
}

watch(
  () => [props.focusSpanId, store.value.status] as const,
  ([spanId, status]) => {
    if (spanId && status === 'ready' && passage.value?.spanIds[0] !== spanId) showSpan(spanId)
  },
  { immediate: true },
)

function showTab(id: string): void {
  tab.value = id
}

// The inspector scrolls as one pane, so a new tab or passage starts at its top.
watch([tab, passage], () => {
  if (top.value?.parentElement) top.value.parentElement.scrollTop = 0
})

defineExpose({ showSpan, showTab })
</script>

<template>
  <div ref="frame" class="frame">
  <SourceSurface
    ref="surface"
    class="paper"
    :source-id="sourceId"
    :layers="layers"
    :marks="marks"
    :focus-span-id="focusSpanId ?? null"
    :storage-key="STORAGE"
    @select="onSelect"
    @mark-click="onMark"
    @object="onObject"
    @reference="onReference"
    @toggle-layer="emit('toggle-layer', $event)"
  >
    <template v-if="$slots.toolbar" #toolbar><slot name="toolbar" /></template>
    <template #navigator-extra>
      <AnalysisNav :analysis="analysis" :error="analysisError" :active="node" :storage-key="`${STORAGE}:analysis`" @node="pickNode" />
    </template>
    <template #inspector>
      <span ref="top" hidden />
      <PTabs v-if="tabList.length > 1" v-model="tab" class="tabs" :tabs="tabList" label="Passage views" />
      <PassagePanel
        v-show="tab === 'passage'"
        :passage="passage"
        :object="object"
        :reference="reference"
        :node="node"
        :facts="facts"
        :analysis="analysis"
        :spans="spans"
        :figure-url="store.figureUrl"
        :who="who"
        :actions="!!actions"
        :closed="!!closed"
        :composing="!!composing"
        @compose="(kind, target) => emit('compose', kind, target)"
        @node="pickNode"
        @span="showSpan"
      >
        <template #composer><slot name="composer" /></template>
      </PassagePanel>
      <template v-for="t in tabs ?? []" :key="t.id">
        <div v-show="tab === t.id" class="pane"><slot :name="t.id" :passage="passage" /></div>
      </template>
    </template>
  </SourceSurface>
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

.paper {
  flex: 1;
  min-height: 0;
}

.tabs {
  position: sticky;
  z-index: 5;
  top: 0;
  padding-inline: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

.pane {
  padding: var(--pn-space-3);
  min-width: 0;
}
</style>
