<script setup lang="ts">
// A source as a working surface: navigator, document with its marks, inspector.
// Generic by design. An embedding view supplies layers and marks and listens for
// what the reader picks. The three panes scroll on their own inside whatever
// height the parent gives, and the layout follows the container's width so a
// parent can place it under other chrome.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useSourceStore, type SourceStore } from '../stores/source'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PTabs from '../ui/PTabs.vue'
import type { ObjectEntry, ReferenceEntry } from './adapters'
import type { Mark } from './highlight'
import LatexSource from './LatexSource.vue'
import LayerMenu from './LayerMenu.vue'
import type { PassageSelection, SourceLayer, SpanMark } from './layers'
import MarkdownSource from './MarkdownSource.vue'
import PdfPane from './PdfPane.vue'
import { usePdfZoom } from './pdfZoom'
import SourceInspector from './SourceInspector.vue'
import SourceNavigator from './SourceNavigator.vue'

const props = withDefaults(
  defineProps<{
    sourceId: string
    layers: readonly SourceLayer[]
    marks: readonly SpanMark[]
    focusSpanId?: string | null
    storageKey?: string
  }>(),
  { focusSpanId: null, storageKey: undefined },
)
const emit = defineEmits<{
  select: [selection: PassageSelection]
  'mark-click': [mark: SpanMark]
  'toggle-layer': [id: string]
  object: [entry: ObjectEntry | null]
  reference: [entry: ReferenceEntry | null]
}>()

const store = shallowRef<SourceStore>(useSourceStore(props.sourceId))
const root = ref<HTMLElement | null>(null)
const pane = ref<InstanceType<typeof PdfPane> | null>(null)
const docScroll = ref<HTMLElement | null>(null)
const zoom = usePdfZoom()

const focus = ref<string | null>(props.focusSpanId)
const selection = ref<PassageSelection | null>(null)
const object = shallowRef<ObjectEntry | null>(null)
const reference = shallowRef<ReferenceEntry | null>(null)
const current = ref<string | null>(null)

// Layout steps measure the container, not the window, because the shell's side
// navigation and any parent chrome take their share first.
const width = ref(0)
const layout = computed(() => (width.value === 0 || width.value >= 1280 ? 'wide' : width.value >= 960 ? 'medium' : width.value >= 640 ? 'stacked' : 'tabs'))
const navOpen = ref(false)
const tab = ref('document')
const tabs = computed(() => [
  { id: 'document', label: 'Document' },
  { id: 'navigator', label: 'Contents' },
  { id: 'inspector', label: 'Details' },
])
const showNav = computed(() => (layout.value === 'tabs' ? tab.value === 'navigator' : layout.value === 'wide' || navOpen.value))
const showDoc = computed(() => layout.value !== 'tabs' || tab.value === 'document')
const showInspector = computed(() => layout.value !== 'tabs' || tab.value === 'inspector')

const on = computed(() => new Set(props.layers.filter((l) => l.on).map((l) => l.id)))
const drawn = computed(() => props.marks.filter((m) => on.value.has(m.layer)))
const textMarks = computed(() => {
  const map = new Map<string, Mark>()
  for (const m of drawn.value) {
    const had = map.get(m.spanId)
    map.set(m.spanId, {
      spanId: m.spanId,
      anchorIds: [...(had?.anchorIds ?? []), m.id],
      status: m.hollow || had?.status ? 'unverified' : null,
      focused: m.spanId === focus.value,
    })
  }
  if (focus.value && !map.has(focus.value)) map.set(focus.value, { spanId: focus.value, anchorIds: [], status: null, focused: true })
  return map
})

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
  setObject((spanId && objects.find((o) => o.span_id === spanId)) || null)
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

function onTextSpan(spanId: string): void {
  const picked = document.getSelection()
  if (picked && !picked.isCollapsed) {
    onPassage({ spanIds: [spanId], quote: picked.toString().replace(/\s+/g, ' ').trim() || null, page: null })
    return
  }
  onSpan(spanId)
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
  if (store.value.mode === 'pdf') {
    await pane.value?.reveal(spanId, block)
  } else {
    await nextTick()
    docScroll.value?.querySelector(`[data-span-id="${CSS.escape(spanId)}"]`)?.scrollIntoView?.({ block })
  }
}

/** Focuses a span and brings it into view. */
function reveal(spanId: string): void {
  focus.value = spanId
  void scrollTo(spanId)
}

function goHeading(spanId: string): void {
  if (layout.value !== 'wide') navOpen.value = false
  focus.value = spanId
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

// Parsed text has no pages, so the current heading comes from the DOM.
function onDocScroll(): void {
  const scroller = docScroll.value
  if (!scroller) return
  const top = scroller.getBoundingClientRect().top + 8
  let best: string | null = null
  for (const h of store.value.structure.outline) {
    const el = scroller.querySelector(`[data-span-id="${CSS.escape(h.span_id)}"]`)
    if (el && el.getBoundingClientRect().top <= top) best = h.span_id
  }
  current.value = best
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

let resize: ResizeObserver | null = null
onMounted(() => {
  if (root.value && 'ResizeObserver' in window) {
    resize = new ResizeObserver((entries) => {
      const next = entries[0]?.contentRect.width ?? 0
      if (next > 0) width.value = next
    })
    resize.observe(root.value)
  }
})
onBeforeUnmount(() => resize?.disconnect())

defineExpose({ reveal })
</script>

<template>
  <div ref="root" class="surface" :class="`is-${layout}`">
    <PTabs v-if="layout === 'tabs'" v-model="tab" class="switch" :tabs="tabs" label="Source views" />
    <div class="panes">
      <aside v-show="showNav" class="nav">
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
      </aside>
      <section v-show="showDoc" class="doc">
        <header class="bar">
          <PButton
            v-if="layout === 'medium' || layout === 'stacked'"
            variant="secondary"
            icon="menu"
            :aria-expanded="navOpen"
            @click="navOpen = !navOpen"
          >
            Contents
          </PButton>
          <span v-if="store.mode === 'pdf'" class="zoom">
            <PButton label="Zoom out" @click="zoom.step(-0.25)">−</PButton>
            <span class="pct pn-num">{{ Math.round(zoom.scale.value * 100) }}%</span>
            <PButton label="Zoom in" @click="zoom.step(0.25)">+</PButton>
            <PButton v-if="!zoom.fitted.value" @click="zoom.fit()">Fit</PButton>
          </span>
          <span v-if="$slots.toolbar" class="tools"><slot name="toolbar" /></span>
          <LayerMenu v-if="layers.length" class="layers" :layers="layers" @toggle-layer="emit('toggle-layer', $event)" />
        </header>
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
            @passage="onPassage"
            @span-click="onSpan"
            @mark-click="onMark"
            @section="current = $event"
          />
          <div v-else ref="docScroll" class="text" @scroll.passive="onDocScroll">
            <LatexSource v-if="store.mode === 'latex'" :files="store.files ?? []" :spans="store.spans" :marks="textMarks" @span-click="onTextSpan" />
            <MarkdownSource v-else :text="store.markdown ?? ''" :spans="store.spans" :marks="textMarks" @span-click="onTextSpan" />
          </div>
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
  grid-template-columns: 260px minmax(0, 1fr) 420px;
  grid-template-rows: minmax(0, 1fr);
  min-height: 0;
}

.nav,
.inspect {
  min-height: 0;
  overflow: auto;
  background: var(--pn-surface);
}

.nav {
  border-right: 1px solid var(--pn-border);
}

.inspect {
  border-left: 1px solid var(--pn-border);
}

.doc {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}

.bar {
  position: relative;
  z-index: 10;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

.zoom,
.tools {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-1);
}

.tools {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--pn-space-2);
  margin-left: auto;
}

.tools + .layers {
  margin-left: 0;
}

.layers {
  margin-left: auto;
}

.pct {
  min-width: 4ch;
  text-align: center;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.doc-body {
  flex: 1;
  min-height: 0;
}

.note {
  margin: var(--pn-space-4);
  color: var(--pn-text-muted);
}

.text {
  height: 100%;
  overflow: auto;
  padding: var(--pn-space-4);
}

.is-medium .panes {
  grid-template-columns: minmax(0, 1fr) 420px;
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

.is-tabs .panes {
  display: block;
}

/* The zoom and layer controls share a row; the embedder's tools take the next. */
.is-tabs .tools {
  order: 1;
  flex: 1 1 100%;
  margin-left: 0;
}

.is-tabs .tools :deep(> *) {
  width: 100%;
}

.is-tabs .layers {
  margin-left: auto;
}

.is-tabs .nav,
.is-tabs .inspect,
.is-tabs .doc {
  height: 100%;
  border: 0;
}
</style>
