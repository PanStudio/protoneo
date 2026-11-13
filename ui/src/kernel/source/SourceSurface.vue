<script setup lang="ts">
// A source as a working surface: navigator, document with its marks, inspector.
// Generic by design. An embedding view supplies layers and marks and listens for
// what the reader picks. The three panes scroll on their own inside whatever
// height the parent gives, and the layout follows the container's width so a
// parent can place it under other chrome. A wrapper may replace the navigator,
// fill a margin beside the pages, and hide the side panes to read alone.
import { computed, ref, shallowRef, watch } from 'vue'
import { useSourceStore, type SourceStore } from '../stores/source'
import PEmpty from '../ui/PEmpty.vue'
import PTabs from '../ui/PTabs.vue'
import type { ObjectEntry, ReferenceEntry } from './adapters'
import type { PassageSelection, SourceLayer, SpanMark } from './layers'
import PdfPane, { type PdfPosition } from './PdfPane.vue'
import { usePdfZoom } from './pdfZoom'
import SourceInspector from './SourceInspector.vue'
import SourceNavigator from './SourceNavigator.vue'
import { useSurfaceLayout } from './surfaceLayout'
import SurfaceBar from './SurfaceBar.vue'
import TextPane from './TextPane.vue'

const props = withDefaults(
  defineProps<{
    sourceId: string
    layers: readonly SourceLayer[]
    marks: readonly SpanMark[]
    focusSpanId?: string | null
    storageKey?: string
    /** Width of the margin beside PDF pages, filled by the `margin` slot. */
    margin?: number
    /** Only the document: the navigator and inspector step aside. */
    alone?: boolean
    /** The inspector's tab on a narrow screen, named for what it holds. */
    inspectorLabel?: string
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
const pane = ref<InstanceType<typeof PdfPane> | null>(null)
const textPane = ref<InstanceType<typeof TextPane> | null>(null)
const zoom = usePdfZoom()

const focus = ref<string | null>(props.focusSpanId)
const selection = ref<PassageSelection | null>(null)
const object = shallowRef<ObjectEntry | null>(null)
const reference = shallowRef<ReferenceEntry | null>(null)
const current = ref<string | null>(null)

const { layout, width } = useSurfaceLayout(root)
const navOpen = ref(false)
const tab = ref('document')
const tabs = computed(() => [{ id: 'document', label: 'Document' }, { id: 'navigator', label: 'Contents' }, { id: 'inspector', label: props.inspectorLabel }])
const showNav = computed(() => !props.alone && (layout.value === 'tabs' ? tab.value === 'navigator' : layout.value === 'wide' || navOpen.value))
const showDoc = computed(() => props.alone || layout.value !== 'tabs' || tab.value === 'document')
const showInspector = computed(() => !props.alone && (layout.value !== 'tabs' || tab.value === 'inspector'))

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

function pageOf(spanId: string): number | null {
  return store.value.spans.find((s) => s.spanId === spanId)?.locator.page ?? null
}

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

function goHeading(spanId: string): void {
  if (layout.value !== 'wide') navOpen.value = false
  onSpan(spanId)
  void scrollTo(spanId, 'start')
}

function goObject(entry: ObjectEntry): void {
  if (layout.value !== 'wide') navOpen.value = false
  setReference(null)
  setObject(entry)
  const target = entry.span_id ?? entry.caption_span_id
  if (target) reveal(target)
  else if (entry.page) void pane.value?.revealAt(entry.page, entry.bbox ? Math.min(entry.bbox[1], entry.bbox[3]) : 0)
}

function goReference(entry: ReferenceEntry): void {
  if (layout.value !== 'wide') navOpen.value = false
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

void open(props.sourceId)
watch(() => props.sourceId, (id) => void open(id))
watch(() => props.focusSpanId, (id) => {
  focus.value = id
  if (id) void scrollTo(id)
})

function onSection(spanId: string | null): void {
  current.value = spanId
  emit('section', spanId)
}

/** On a phone the inspector is a tab; a wrapper that opens something there shows it.
    A link can ask before the surface has measured itself, so the ask waits for the width. */
let inspectorAsked = false
function showInspectorTab(): void {
  if (layout.value === 'tabs') tab.value = 'inspector'
  else inspectorAsked = width.value === 0
}
watch(width, () => {
  if (inspectorAsked && layout.value === 'tabs') tab.value = 'inspector'
  inspectorAsked = false
})

defineExpose({
  reveal,
  goHeading,
  goObject,
  showInspectorTab,
  page: (direction: 1 | -1) => pane.value?.page(direction),
  /** Puts a point of a page at the top edge at once, for returning to a saved place. */
  revealAt: (page: number, y: number) => pane.value?.revealAt(page, y, 'auto', 0),
})
</script>

<template>
  <div ref="root" class="surface" :class="[`is-${layout}`, { 'is-alone': alone }]">
    <PTabs v-if="layout === 'tabs' && !alone" v-model="tab" class="switch" :tabs="tabs" label="Source views" />
    <div class="panes">
      <aside v-show="showNav" class="nav">
        <slot
          name="navigator"
          :structure="store.structure"
          :current="current"
          :object="object"
          :reference="reference"
          :heading="goHeading"
          :go-object="goObject"
          :go-reference="goReference"
        >
        <SourceNavigator
          :structure="store.structure"
          :current-span-id="current"
          :active-object="object"
          :active-reference="reference"
          :storage-key="storageKey"
          :figure-url="store.figureUrl"
          @heading="goHeading($event.span_id)"
          @object="goObject"
          @reference="goReference"
        >
          <template #extra><slot name="navigator-extra" /></template>
        </SourceNavigator>
        </slot>
      </aside>
      <section v-show="showDoc" class="doc">
        <SurfaceBar
          :layers="layers"
          :zoom="store.mode === 'pdf' ? zoom : null"
          :nav-toggle="layout === 'medium' || layout === 'stacked'"
          :nav-open="navOpen"
          @toggle-nav="navOpen = !navOpen"
          @toggle-layer="emit('toggle-layer', $event)"
        >
          <template v-if="$slots.toolbar" #default><slot name="toolbar" /></template>
        </SurfaceBar>
        <div class="doc-body">
          <p v-if="store.status === 'loading' || store.status === 'idle'" class="note">Loading source.</p>
          <PEmpty v-else-if="store.status === 'error'" class="note" title="Could not load the source" tone="bad" icon="alert">{{ store.error?.message }}</PEmpty>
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
            :spans="store.spans"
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
  position: relative;
  flex: 1;
  display: grid;
  grid-template-columns: 264px minmax(0, 1fr) clamp(400px, 31vw, 540px);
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

.nav {
  border-right: 1px solid var(--pn-border);
}

.inspect {
  border-left: 1px solid var(--pn-border);
}

.doc {
  container: doc / inline-size;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}

.doc-body {
  flex: 1;
  min-height: 0;
}

.note {
  margin: var(--pn-space-4);
  color: var(--pn-text-muted);
}

.is-medium .panes {
  grid-template-columns: minmax(0, 1fr) clamp(380px, 36vw, 480px);
}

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

.is-stacked .inspect {
  border-left: 0;
  border-top: 1px solid var(--pn-border);
}

.switch {
  flex: none;
  padding-inline: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
}

.is-tabs .panes,
.is-alone .panes {
  display: block;
}

.is-alone .doc {
  height: 100%;
}

.is-tabs .nav,
.is-tabs .inspect,
.is-tabs .doc {
  height: 100%;
  border: 0;
}
</style>
