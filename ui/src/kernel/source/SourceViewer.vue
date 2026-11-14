<script setup lang="ts">
// A source with its evidence highlighted. PDFs render page by page with span
// boxes over the page; LaTeX shows files with line numbers; everything else
// shows the parsed Markdown. The anchor rail lists citations into the source.
// Embeddable: props in, anchor-click and span-click out.
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useSourceStore, type SourceStore } from '../stores/source'
import type { Anchor } from './adapters'
import AnchorRail from './AnchorRail.vue'
import { marks, pageRects, spanBoxes } from './highlight'
import LatexSource from './LatexSource.vue'
import MarkdownSource from './MarkdownSource.vue'
import { closePdf, openPdf, pdfFailure, type PDFDocumentProxy, type PDFPageProxy } from './pdf'
import PdfPage from './PdfPage.vue'
import { smooth } from './pdfScroll'
import { revealInPane } from './reveal'
import { useTextLayerSelection } from './textSelection'
import WaitingSheet from './WaitingSheet.vue'
import PEmpty from '../ui/PEmpty.vue'

const props = withDefaults(
  defineProps<{ sourceId: string; anchors?: readonly Anchor[]; focusSpanId?: string | null; rail?: boolean }>(),
  { anchors: () => [], focusSpanId: null, rail: true },
)
const emit = defineEmits<{ 'anchor-click': [anchor: Anchor]; 'span-click': [spanId: string] }>()

const store = shallowRef<SourceStore>(useSourceStore(props.sourceId))
const focus = ref<string | null>(props.focusSpanId)
const root = ref<HTMLElement | null>(null)
const scale = ref(1.25)
// PDF pages fit the pane width until the user zooms by hand.
const fitted = ref(true)
let observer: ResizeObserver | null = null
useTextLayerSelection(root)

function fit(): void {
  const first = pages.value[0]
  if (!fitted.value || !first || !root.value) return
  const width = root.value.clientWidth - 8
  const natural = first.getViewport({ scale: 1 }).width
  if (width > 0 && natural > 0) scale.value = Math.max(0.4, Math.min(2.5, width / natural))
}

function zoom(delta: number): void {
  fitted.value = false
  scale.value = Math.min(3, Math.max(0.4, scale.value + delta))
}
const pages = shallowRef<PDFPageProxy[]>([])
const pdfError = ref<string | null>(null)
let doc: PDFDocumentProxy | null = null

// The id stands in only when the source never came; a wait shows no title yet.
const title = computed(() => store.value.source?.title ?? (store.value.status === 'error' ? props.sourceId : ''))
const markMap = computed(() => marks(store.value.spans, props.anchors, focus.value))
const heights = computed(() => new Map(pages.value.map((p) => [p.pageNumber, p.getViewport({ scale: 1 }).height])))
const rects = computed(() => pageRects(store.value.spans, markMap.value, heights.value, store.value.origin))
const boxes = computed(() => spanBoxes(store.value.spans, heights.value, store.value.origin))

async function loadPdf(): Promise<void> {
  pdfError.value = null
  try {
    doc = await openPdf(store.value.fileUrl)
    const loaded: PDFPageProxy[] = []
    for (let n = 1; n <= doc.numPages; n++) loaded.push(await doc.getPage(n))
    pages.value = loaded
    fit()
    if (!observer && root.value && 'ResizeObserver' in window) {
      observer = new ResizeObserver(() => fit())
      observer.observe(root.value)
    }
  } catch (cause) {
    pdfError.value = pdfFailure(cause)
  }
}

async function open(sourceId: string): Promise<void> {
  if (doc) closePdf(doc)
  doc = null
  pages.value = []
  store.value = useSourceStore(sourceId)
  await store.value.load()
  if (store.value.mode === 'pdf') await loadPdf()
  await reveal(focus.value)
}

async function reveal(spanId: string | null): Promise<void> {
  if (!spanId) return
  await nextTick()
  const el = root.value?.querySelector(`[data-span-id="${CSS.escape(spanId)}"]`)
  revealInPane(el, 'center', smooth())
}

function select(spanId: string): void {
  focus.value = spanId
  emit('span-click', spanId)
}

function selectAnchor(anchor: Anchor): void {
  focus.value = anchor.span_id
  emit('anchor-click', anchor)
  void reveal(anchor.span_id)
}

void open(props.sourceId)
watch(() => props.sourceId, (id) => void open(id))
watch(
  () => props.focusSpanId,
  (id) => {
    focus.value = id
    void reveal(id)
  },
)
// For a second click on the span already in focus, which changes no prop.
defineExpose({ reveal })
onBeforeUnmount(() => {
  observer?.disconnect()
  if (doc) closePdf(doc)
})
</script>

<template>
  <div class="viewer" :class="{ 'with-rail': rail }">
    <header class="bar">
      <strong class="title" :title="title">{{ title }}</strong>
      <span v-if="store.mode === 'pdf' && pages.length" class="muted">{{ pages.length }} {{ pages.length === 1 ? 'page' : 'pages' }}</span>
      <span v-if="store.mode === 'pdf' && pages.length" class="zoom">
        <button type="button" class="z" aria-label="Zoom out" @click="zoom(-0.25)">−</button>
        {{ Math.round(scale * 100) }}%
        <button type="button" class="z" aria-label="Zoom in" @click="zoom(0.25)">+</button>
        <button v-if="!fitted" type="button" class="z fitb" @click="fitted = true; fit()">Fit</button>
      </span>
    </header>
    <div ref="root" class="doc">
      <WaitingSheet v-if="store.status === 'loading' || store.status === 'idle'" flow />
      <PEmpty v-else-if="store.status === 'error'" class="failed" title="Could not load the source" tone="bad" :retry="() => open(sourceId)">{{ store.error?.message }}</PEmpty>
      <p v-else-if="store.source && store.source.status !== 'ready'" class="muted">
        This source is {{ store.source.status }}.<template v-if="store.source.error"> {{ store.source.error }}</template>
      </p>
      <template v-else-if="store.status === 'ready'">
        <template v-if="store.mode === 'pdf'">
          <PEmpty v-if="pdfError" class="failed" title="The PDF did not open" tone="bad" :retry="loadPdf">{{ pdfError }}</PEmpty>
          <WaitingSheet v-else-if="pages.length === 0" label="Rendering the pages" flow />
          <div class="pages">
            <PdfPage
              v-for="page in pages"
              :key="page.pageNumber"
              :page="page"
              :scale="scale"
              :rects="rects.get(page.pageNumber) ?? []"
              :boxes="boxes.get(page.pageNumber) ?? []"
              @span-click="select"
            />
          </div>
        </template>
        <LatexSource v-else-if="store.mode === 'latex'" :files="store.files ?? []" :spans="store.spans" :marks="markMap" @span-click="select" />
        <MarkdownSource v-else :text="store.markdown ?? ''" :spans="store.spans" :marks="markMap" @span-click="select" />
      </template>
    </div>
    <AnchorRail v-if="rail" class="rail" :anchors="anchors" :spans="store.spans" :focus-span-id="focus" @anchor-click="selectAnchor" />
  </div>
</template>

<style scoped>
.viewer {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--pn-space-3) var(--pn-space-4);
  align-items: start;
}

.viewer.with-rail {
  grid-template-columns: minmax(0, 1fr) minmax(220px, 300px);
}

.doc {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  min-width: 0;
  overflow-x: auto;
}

/* The zoom stays in reach as the pages go by. Whoever holds the viewer names
   the ground it scrolls over in --viewer-bg. */
.bar {
  grid-column: 1 / -1;
  position: sticky;
  top: 0;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  min-width: 0;
  /* The zoom's 30px buttons come with the pages; the bar is already that tall. */
  min-height: calc(30px + 2 * var(--pn-space-2) + 1px);
  padding-block: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border);
  background: var(--viewer-bg, var(--pn-bg));
}

.title {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--pn-font-source);
  font-weight: 500;
  font-size: var(--pn-text-md);
  line-height: 1.3;
}

.muted {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: 13px;
}

.bar .muted {
  white-space: nowrap;
}

.failed {
  max-width: 60ch;
}

.zoom {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.fitb {
  width: auto !important;
  padding: 0 6px;
}

.z {
  font: inherit;
  width: 30px;
  height: 30px;
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  color: var(--pn-text-muted);
  cursor: pointer;
}

.z:hover {
  border-color: var(--pn-border-strong);
  color: var(--pn-text);
}

.pages {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.rail {
  position: sticky;
  top: calc(var(--pn-topbar-height) + var(--pn-space-3));
  max-height: calc(100vh - var(--pn-topbar-height) - var(--pn-space-5));
  overflow: auto;
}

@media (max-width: 900px) {
  .viewer.with-rail {
    grid-template-columns: minmax(0, 1fr);
  }

  .rail {
    position: static;
    max-height: none;
  }
}
</style>
