<script setup lang="ts">
// A source as a working surface: navigator, document with its marks, inspector. Generic:
// a view supplies layers and marks and listens for what the reader picks. The panes scroll
// inside the parent's height and the layout follows its width. The page has the stage: the
// contents fold to a thumb index, and a wrapper may fill a margin or hide the side panes.
import { computed, defineAsyncComponent, ref, shallowRef, watch } from 'vue'
import { useSourceStore, type SourceStore } from '../stores/source'
import PEmpty from '../ui/PEmpty.vue'
import PTabs from '../ui/PTabs.vue'
import type { ObjectEntry, ReferenceEntry } from './adapters'
import type { PassageSelection, SourceLayer, SpanMark } from './layers'
import PdfPane, { type PdfPosition } from './PdfPane.vue'
import { usePdfZoom, type ZoomKey } from './pdfZoom'
import SourceNavigator from './SourceNavigator.vue'
import SourceRail from './SourceRail.vue'
import { useSurfaceLayout, useSurfacePanes } from './surfaceLayout'
import SurfaceBar from './SurfaceBar.vue'
import TextPane from './TextPane.vue'
import WaitingSheet from './WaitingSheet.vue'
const SourceInspector = defineAsyncComponent(() => import('./SourceInspector.vue')) // the default, when no inspector slot is given

const props = withDefaults(
  defineProps<{
    sourceId: string
    layers: readonly SourceLayer[]
    marks: readonly SpanMark[]
    focusSpanId?: string | null
    storageKey?: string
    /** Width of the margin beside PDF pages, filled by the `margin` slot. */
    margin?: number
    /** The page alone: wider, the side panes step aside; a phone keeps its views, one at a time. */
    alone?: boolean
    /** The inspector's tab on a narrow screen, named for what it holds. */
    inspectorLabel?: string
    /** Stacked, the inspector folds to its first row and the page takes the height. */
    peek?: boolean
  }>(),
  { focusSpanId: null, storageKey: undefined, margin: 0, alone: false, inspectorLabel: 'Details' },
)
const emit = defineEmits<{
  select: [selection: PassageSelection]
  'mark-click': [mark: SpanMark]
  'toggle-layer': [id: string]
  object: [entry: ObjectEntry | null]
  reference: [entry: ReferenceEntry | null]
  section: [spanId: string | null]
  position: [at: PdfPosition]
}>()

const store = shallowRef<SourceStore>(useSourceStore(props.sourceId))
const root = ref<HTMLElement | null>(null)
const docEl = ref<HTMLElement | null>(null)
const pane = ref<InstanceType<typeof PdfPane> | null>(null)
const textPane = ref<InstanceType<typeof TextPane> | null>(null)
const zoom = usePdfZoom(() => props.sourceId)

const focus = ref<string | null>(props.focusSpanId)
const selection = ref<PassageSelection | null>(null)
const object = shallowRef<ObjectEntry | null>(null)
const reference = shallowRef<ReferenceEntry | null>(null)
const current = ref<string | null>(null)

const { layout, navOpen, tab, rail, showNav, showDoc, showInspector, toggleNav, settle, showInspectorTab, showDocTab } = useSurfacePanes(root, () => props.alone)
const { width: docWidth } = useSurfaceLayout(docEl)
const tabs = computed(() => [{ id: 'document', label: 'Document' }, { id: 'navigator', label: 'Contents' }, { id: 'inspector', label: props.inspectorLabel }])

const on = computed(() => new Set(props.layers.filter((l) => l.on).map((l) => l.id)))
const drawn = computed(() => props.marks.filter((m) => on.value.has(m.layer)))

function setObject(next: ObjectEntry | null): void {
  if (next === object.value) return
  object.value = next
  emit('object', next)
}

function setReference(next: ReferenceEntry | null): void {
  if (next === reference.value) return
  reference.value = next
  emit('reference', next)
}

/** A span that is an object or a reference opens as one in the inspector. */
function openSpanDetail(spanId: string | null): void {
  const { objects, references } = store.value.structure
  setObject((spanId && objects.find((o) => (o.span_id ?? o.caption_span_id) === spanId)) || null)
  setReference((spanId && references.find((r) => r.span_id === spanId)) || null)
}

const pageOf = (spanId: string): number | null => store.value.spans.find((s) => s.spanId === spanId)?.locator.page ?? null

function onPassage(next: PassageSelection): void {
  selection.value = next
  focus.value = null
  openSpanDetail(null)
  emit('select', next)
}

function onSpan(spanId: string): void {
  pane.value?.clearPassage()
  focus.value = spanId
  openSpanDetail(spanId)
  const next = { spanIds: [spanId], quote: null, page: pageOf(spanId) }
  selection.value = next
  emit('select', next)
}

function onMark(mark: SpanMark): void {
  pane.value?.clearPassage()
  focus.value = mark.spanId
  selection.value = { spanIds: [mark.spanId], quote: null, page: pageOf(mark.spanId) }
  openSpanDetail(mark.spanId)
  emit('mark-click', mark)
  void scrollTo(mark.spanId)
}

async function scrollTo(spanId: string, block: 'center' | 'start' = 'center'): Promise<void> {
  if (layout.value === 'tabs') tab.value = 'document'
  await (store.value.mode === 'pdf' ? pane.value : textPane.value)?.reveal(spanId, block)
}

/** Focuses a span and brings it into view. */
function reveal(spanId: string): void {
  focus.value = spanId
  void scrollTo(spanId)
}

/** As reveal, with the words a citation quotes painted where the page has them; false when it has not. */
async function ground(spanId: string, quote: string): Promise<boolean> {
  focus.value = spanId
  if (layout.value === 'tabs') tab.value = 'document'
  return store.value.mode === 'pdf' && pane.value ? pane.value.ground(spanId, quote) : scrollTo(spanId).then(() => false)
}

function goHeading(spanId: string): void {
  settle()
  onSpan(spanId)
  void scrollTo(spanId, 'start')
}

function goObject(entry: ObjectEntry): void {
  settle()
  setReference(null)
  setObject(entry)
  const target = entry.span_id ?? entry.caption_span_id
  if (target) reveal(target)
  else if (entry.page) void pane.value?.revealAt(entry.page, entry.bbox ? Math.min(entry.bbox[1], entry.bbox[3]) : 0)
}

function goReference(entry: ReferenceEntry): void {
  settle()
  setObject(null)
  setReference(entry)
  reveal(entry.span_id)
}

async function open(sourceId: string): Promise<void> {
  store.value = useSourceStore(sourceId)
  selection.value = null
  setObject(null)
  setReference(null)
  void store.value.loadStructure()
  await store.value.load()
  if (focus.value) void scrollTo(focus.value)
}

watch(() => props.sourceId, (id) => void open(id), { immediate: true })
watch(() => props.focusSpanId, (id) => {
  focus.value = id
  if (id) void scrollTo(id)
})

function onSection(spanId: string | null): void {
  current.value = spanId
  emit('section', spanId)
}

defineExpose({
  reveal,
  ground,
  goHeading,
  goObject,
  goReference,
  showInspectorTab,
  showDocTab,
  toggleNav,
  /** The document pane's width, for a wrapper sizing what sits beside the pages. */
  docWidth,
  page: (direction: 1 | -1) => pane.value?.page(direction),
  zoomKey: (action: ZoomKey) => store.value.mode === 'pdf' && zoom.key(action),
  /** Puts a point of a page at the top edge at once, for returning to a saved place. */
  revealAt: (page: number, y: number) => pane.value?.revealAt(page, y, 'auto', 0),
})
</script>

<template>
  <div ref="root" class="surface" :class="[`is-${layout}`, { 'is-alone': alone, 'is-folded': rail, 'is-peek': peek }]">
    <div v-if="layout === 'tabs'" class="switch">
      <PTabs v-model="tab" class="views" :tabs="tabs" label="Source views" />
      <slot name="switch" />
    </div>
    <div class="panes">
      <aside v-if="rail" class="rail">
        <SourceRail :outline="store.structure.outline" :current-span-id="current" @open="toggleNav" @heading="goHeading($event.span_id)" />
      </aside>
      <aside v-show="showNav" class="nav">
        <SourceNavigator
          :structure="store.structure"
          :current-span-id="current"
          :active-object="object"
          :active-reference="reference"
          :storage-key="storageKey"
          :figure-url="store.figureUrl"
          :foldable="layout !== 'tabs'"
          @heading="goHeading($event.span_id)"
          @object="goObject"
          @reference="goReference"
          @fold="toggleNav"
        >
          <template #extra><slot name="navigator-extra" /></template>
        </SourceNavigator>
      </aside>
      <section v-show="showDoc" ref="docEl" class="doc">
        <SurfaceBar
          :layers="layers"
          :zoom="store.mode === 'pdf' ? zoom : null"
          :nav-toggle="layout === 'stacked'"
          :nav-open="navOpen"
          :settled="store.status === 'ready'"
          @toggle-nav="toggleNav"
          @toggle-layer="emit('toggle-layer', $event)"
        >
          <template v-if="$slots.toolbar" #default><slot name="toolbar" /></template>
          <template v-if="$slots.note" #note><slot name="note" /></template>
        </SurfaceBar>
        <div class="doc-body">
          <WaitingSheet v-if="store.status === 'loading' || store.status === 'idle'" :compact="layout === 'tabs'" />
          <PEmpty v-else-if="store.status === 'error'" class="note" title="Could not load the source" tone="bad" icon="alert" :retry="() => open(sourceId)">{{ store.error?.message }}</PEmpty>
          <PEmpty v-else-if="store.source && store.source.status !== 'ready'" class="note" :title="`This source is ${store.source.status}`" icon="document">
            {{ store.source.error ?? 'It opens here once parsing finishes.' }}
          </PEmpty>
          <PdfPane
            v-else-if="store.mode === 'pdf'"
            ref="pane"
            :file-url="store.fileUrl"
            :spans="store.spans"
            :origin="store.origin"
            :marks="drawn"
            :outline="store.structure.outline"
            :focus-span-id="focus"
            :zoom="zoom"
            :compact="layout === 'tabs'"
            :margin="layout === 'tabs' ? 0 : margin"
            @passage="onPassage"
            @span-click="onSpan"
            @mark-click="onMark"
            @section="onSection"
            @position="emit('position', $event)"
          >
            <template #margin="m"><slot name="margin" v-bind="m" /></template>
          </PdfPane>
          <TextPane
            v-else
            ref="textPane"
            :mode="store.mode"
            :files="store.files ?? []"
            :markdown="store.markdown ?? ''"
            :spans="store.spans"
            :marks="drawn"
            :outline="store.structure.outline"
            :focus-span-id="focus"
            @passage="onPassage"
            @span-click="onSpan"
            @section="onSection"
          />
        </div>
      </section>
      <aside v-show="showInspector" class="inspect">
        <slot name="inspector" :selection="selection" :object="object" :reference="reference">
          <SourceInspector
            :selection="selection"
            :object="object"
            :reference="reference"
            :spans="store.spans" :outline="store.structure.outline" :title="store.source?.title"
            :figure-url="store.figureUrl"
            @span-link="reveal"
          />
        </slot>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.surface {
  container: surface / inline-size;
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 0;
  min-width: 0;
  border-top: 1px solid var(--pn-border);
}

.panes {
  --inspect-w: clamp(380px, 30cqw, 480px);
  position: relative;
  flex: 1;
  display: grid;
  grid-template-columns: 248px minmax(0, 1fr) var(--inspect-w);
  grid-template-rows: minmax(0, 1fr);
  min-height: 0;
}

.nav,
.inspect {
  min-height: 0;
  overflow: auto;
  background: var(--pn-bg);
  scrollbar-width: thin;
}

.nav,
.rail {
  border-right: 1px solid var(--pn-border);
}

/* The thumb index lets a section's name slide out over the page. */
.rail {
  position: relative;
  z-index: 12;
  min-height: 0;
  background: var(--pn-bg);
}

.is-folded .panes { grid-template-columns: 44px minmax(0, 1fr) var(--inspect-w); }

.inspect { border-left: 1px solid var(--pn-border); }

.doc {
  container: doc / inline-size;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}

.doc-body { position: relative; flex: 1; min-height: 0; }

.note { margin: var(--pn-space-4); color: var(--pn-text-muted); }

.is-medium .panes { --inspect-w: clamp(360px, 36cqw, 440px); }

.is-medium .nav,
.is-stacked .nav {
  position: absolute;
  z-index: 15;
  top: 0;
  bottom: 0;
  left: 0;
  width: min(320px, 85%);
  box-shadow: var(--pn-shadow);
}

.is-stacked .panes {
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: minmax(0, 3fr) minmax(0, 2fr);
}

.is-stacked.is-peek .panes { grid-template-rows: minmax(0, 1fr) auto; }

.is-stacked .inspect {
  border-left: 0;
  border-top: 1px solid var(--pn-border);
}

/* A phone's views, and at the end whatever the wrapper adds to them. */
.switch {
  flex: none;
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  padding-inline: var(--pn-space-3) var(--pn-space-1);
  border-bottom: 1px solid var(--pn-border);
}
.views { flex: 1; min-width: 0; }

.is-tabs .panes,
.is-alone .panes {
  display: block;
}

.is-alone .doc,
.is-tabs .nav,
.is-tabs .inspect,
.is-tabs .doc {
  height: 100%;
  border: 0;
}
</style>
