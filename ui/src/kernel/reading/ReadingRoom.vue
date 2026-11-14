<script setup lang="ts">
// The reading room: one source to read, annotate and ask, before, during and after a run. It wraps the
// source surface: notation and terms in the navigator, Passage · Ask · Notes in the inspector, notes in
// the margin when there is room, single keys for moving and zoom, and it reopens where the reader left off.
import { computed, defineAsyncComponent, nextTick, ref, shallowRef, watch } from 'vue'
import { useSourceNoun } from '../record/verify'
import type { ObjectEntry, ReferenceEntry } from '../source/adapters'
import type { PassageSelection, SourceLayer, SpanMark } from '../source/layers'
import type { PdfPosition } from '../source/PdfPane.vue'
import SourceSurface from '../source/SourceSurface.vue'
import { useSurfaceLayout } from '../source/surfaceLayout'
import PButton from '../ui/PButton.vue'
import { useSourceStore } from '../stores/source'
import { useAidsStore } from './aids'
import { provideHeadingReads } from './clock'
import { AI_TEXT_LAYER, aiTextMarks, useAiTextStore } from './aitext'
import { leaveField, useRoomKeys } from './keys'
import { useNotesStore } from './notes'
import NotesMargin from './NotesMargin.vue'
import { useReaderStore } from './reader'
import { useReadingPlace } from './place'
import RoomTabs, { type RoomTab } from './RoomTabs.vue'
import RoomTools from './RoomTools.vue'
import { noteMarks, NOTES_LAYER, notesLayerOn, roomGroups, saveNotesLayer, selectionRect, spanPlace } from './room'
import { useSheet } from './sheet'
import { useRoomSteps } from './steps'
import { useGround } from './ground'
import type { DefinitionAid } from './types'

const props = withDefaults(
  defineProps<{
    sourceId: string
    layers: readonly SourceLayer[]
    marks: readonly SpanMark[]
    focusSpanId?: string | null
    storageKey?: string
    /** Conversations started here may cite this run's record. */
    runId?: string | null
    /** The run still takes notes from its chair; a finished run does not. */
    sendable?: boolean
    /** App tabs, a group between the source's own and your notes, each filled by a slot of the same id. */
    tabs?: readonly RoomTab[]
    /** Names the app's group of tabs: whose work they show. */
    tabsLabel?: string
    /** The app's own views of the source, ahead of the room's in its group; filled like `tabs`. */
    leadTabs?: readonly RoomTab[]
    /** What j and k step through in an app's tab, by its id; false at either end. */
    steps?: Readonly<Record<string, (direction: 1 | -1) => boolean>>
  }>(),
  { focusSpanId: null, storageKey: undefined, runId: null, sendable: true, tabs: () => [], tabsLabel: 'Run', leadTabs: () => [], steps: () => ({}) },
)
const emit = defineEmits<{
  select: [selection: PassageSelection]
  'mark-click': [mark: SpanMark]
  'toggle-layer': [id: string]
  object: [entry: ObjectEntry | null]
  reference: [entry: ReferenceEntry | null]
  /** A reader answer cited an event of the run's record. */
  event: [eventId: string]
}>()
const tab = defineModel<string>('tab', { default: 'passage' })
/** The passage in hand; an app may set it too, as its own lists open passages. */
const passage = defineModel<PassageSelection | null>('passage', { default: null })

const MARGIN = 232
// Opened on demand, so they stay out of the room's first load.
const KeyHelp = defineAsyncComponent(() => import('./KeyHelp.vue'))
const AiTextPanel = defineAsyncComponent(() => import('./AiTextPanel.vue'))
const SelectionMenu = defineAsyncComponent(() => import('./SelectionMenu.vue'))
const PaperPeek = defineAsyncComponent(() => import('./PaperPeek.vue'))
const GroundNote = defineAsyncComponent(() => import('./GroundNote.vue'))
// Mounted hidden with the room, so they are in hand by the time anyone asks or notes.
const AskPanel = defineAsyncComponent(() => import('./AskPanel.vue'))
const NotesPanel = defineAsyncComponent(() => import('./NotesPanel.vue'))
// Only where the page brings no passage view of its own; the review desk does.
const SourceInspector = defineAsyncComponent(() => import('../source/SourceInspector.vue'))
const NotationList = defineAsyncComponent(() => import('./NotationList.vue')) // last in the contents
const PassageHints = defineAsyncComponent(() => import('./PassageHints.vue'))

const noun = useSourceNoun()
const store = computed(() => useSourceStore(props.sourceId))
const notes = computed(() => useNotesStore(props.sourceId))
const reader = computed(() => useReaderStore(props.sourceId, props.runId))
const aids = computed(() => useAidsStore(props.sourceId))
const aiText = computed(() => useAiTextStore(props.sourceId))

const root = ref<HTMLElement | null>(null)
const surface = ref<InstanceType<typeof SourceSurface> | null>(null)
const tools = ref<InstanceType<typeof RoomTools> | null>(null)
const askPanel = ref<{ focus: () => void; step: (direction: 1 | -1) => boolean } | null>(null)
const notesPanel = ref<{ step: (direction: 1 | -1) => boolean } | null>(null)
const top = ref<HTMLElement | null>(null)
const body = ref<HTMLElement | null>(null)

const section = ref<string | null>(null)
const alone = ref(false)
const help = ref(false)
const composing = ref(false)
const activeNote = ref<string | null>(null)
const question = ref('')
const menu = shallowRef<{ rect: DOMRect; quote: string | null; page: number | null; definitions: DefinitionAid[] | null } | null>(null)
const notesOn = ref(notesLayerOn())
// Off until asked for: the reader chooses when to see the page through this lens.
const aiTextOn = ref(false)

const { layout } = useSurfaceLayout(root)
provideHeadingReads(() => props.sourceId)
// A tablet folds the side pane to its row of views until the reader asks for one; a link to a passage or a view asks.
const sheet = useSheet(layout, tab, () => (tab.value !== 'passage' && !props.leadTabs.some((t) => t.id === tab.value)) || !!props.focusSpanId)
const appTabs = computed(() => [...props.leadTabs, ...props.tabs])
// The page keeps a comfortable size; the margin opens only when there is room beside it.
const docWidth = computed(() => (layout.value === 'tabs' ? 0 : (surface.value?.docWidth ?? 0)))
// Only a note whose passage has a box on a page can sit in the margin; the rest live in the Notes tab.
const placeable = computed(() => notes.value.notes.some((n) => !!spanById.value.get(n.anchor.span_ids[0] ?? '')?.locator.bbox))
const margin = computed(() => (notesOn.value && placeable.value && store.value.mode === 'pdf' && docWidth.value >= 980 ? MARGIN : 0))

const aiPassages = computed(() => aiText.value.report?.passages ?? [])
const layers = computed<SourceLayer[]>(() => [
  ...props.layers,
  { id: NOTES_LAYER, label: 'Your notes', on: notesOn.value, count: notes.value.notes.length },
  ...(aiPassages.value.length ? [{ id: AI_TEXT_LAYER, label: 'Machine-typical passages', on: aiTextOn.value, count: aiPassages.value.length }] : []),
])
const marks = computed(() => [
  // Yours first: a crowded gutter row folds the panel's marks into +n, never your notes.
  ...(margin.value ? [] : noteMarks(notes.value.notes)),
  ...props.marks,
  ...(aiTextOn.value ? aiTextMarks(aiPassages.value) : []),
])

const spanById = computed(() => new Map(store.value.spans.map((s) => [s.spanId, s])))
const order = computed(() => new Map(store.value.spans.map((s, i) => [s.spanId, i])))
const pageOf = (spanId: string) => spanById.value.get(spanId)?.locator.page ?? null
const spanInfo = (id: string, s = spanById.value.get(id)) => (s ? { page: s.locator.page, label: `s:${String(s.seq).padStart(3, '0')}` } : null)
/** Where a note sits, in the words its card shows: the page, or the span's own label where there are no pages. */
const placeOf = (id: string) => spanPlace(spanById.value.get(id))

// Three kinds of work, in their materials: the source's own tools, the app's machines, your notes.
const groups = computed(() =>
  roomGroups({
    noun: noun(),
    asked: reader.value.current?.exchanges.length ?? 0,
    notes: notes.value.notes.length,
    aiText: aiText.value.status !== 'unavailable',
    app: props.tabs,
    appLabel: props.tabsLabel,
    lead: props.leadTabs,
  }),
)
const { unplaced, ground, dismiss, held } = useGround(() => store.value, () => surface.value)

function show(id: string): void {
  if (layout.value !== 'tabs') alone.value = false
  sheet.show()
  tab.value = id
  surface.value?.showInspectorTab()
}

function hold(next: PassageSelection | null): void {
  passage.value = next
  menu.value = null
}

function onSelect(next: PassageSelection): void {
  dismiss()
  hold(next)
  emit('select', next)
  const rect = next.quote ? selectionRect() : null
  if (rect) menu.value = { rect, quote: next.quote, page: next.page, definitions: null }
  if (tab.value !== 'notes' && tab.value !== 'ask') tab.value = 'passage'
}

function onMark(mark: SpanMark): void {
  sheet.show()
  if (mark.layer === NOTES_LAYER) return openNote(mark.id.slice('note:'.length), false)
  if (mark.quote) showSpan(mark.spanId, mark.quote)
  else hold({ spanIds: [mark.spanId], quote: null, page: pageOf(mark.spanId) })
  if (mark.layer === AI_TEXT_LAYER) return show('ai-text')
  emit('mark-click', mark)
}

function onSpanOf(entry: { span_id?: string | null; caption_span_id?: string | null } | null): void {
  const spanId = entry ? (entry.span_id ?? entry.caption_span_id ?? null) : null
  if (spanId) hold({ spanIds: [spanId], quote: null, page: pageOf(spanId) })
  if (entry) sheet.show()
}

/**
 * Moves the page to a span and puts it in hand. A citation's words are painted on the page and held only when the
 * source holds them; a find in the paper paints its words, holds the whole passage and leaves the sheet as it was.
 */
function showSpan(spanId: string, quote: string | null = null, found = false): void {
  if (!found) sheet.show()
  const take = () => hold({ spanIds: [spanId], quote: found ? null : held(spanId, quote), page: pageOf(spanId) })
  take()
  if (quote) return void ground(spanId, quote, take)
  dismiss()
  surface.value?.reveal(spanId)
}

function openNote(noteId: string, reveal = true): void {
  activeNote.value = noteId
  show('notes')
  const spanId = notes.value.notes.find((n) => n.note_id === noteId)?.anchor.span_ids[0]
  if (spanId && reveal) surface.value?.reveal(spanId)
}

/** A note on what an answer or the estimate is about, written by you in the Notes view. */
function noteOn(next: PassageSelection | null): void {
  hold(next)
  note()
}

function note(): void {
  menu.value = null
  composing.value = false
  void nextTick(() => (composing.value = true))
  show('notes')
}

async function ask(): Promise<void> {
  menu.value = null
  show('ask')
  await nextTick()
  askPanel.value?.focus()
}

function define(): boolean {
  const quote = menu.value?.quote
  if (!menu.value || !quote) return false
  menu.value = { ...menu.value, definitions: aids.value.define(quote.trim()) }
  return true
}

function askMeaning(): void {
  const term = menu.value?.quote?.trim() ?? ''
  question.value = `What does “${term}” mean in this ${noun()}?`
  void ask()
}

function toggleLayer(id: string): void {
  if (id === AI_TEXT_LAYER) return void (aiTextOn.value = !aiTextOn.value)
  if (id !== NOTES_LAYER) return emit('toggle-layer', id)
  notesOn.value = !notesOn.value
  saveNotesLayer(notesOn.value)
}

useRoomKeys(() => !!root.value?.getClientRects().length, (action) => {
  switch (action) {
    case 'search': surface.value?.showDocTab(); return void nextTick(() => tools.value?.focus())
    case 'note': return note()
    case 'ask': return void ask()
    case 'define': return define()
    case 'alone': return void (alone.value = !alone.value)
    case 'outline': return void surface.value?.toggleNav()
    case 'help': return void (help.value = true)
    case 'zoom-in': case 'zoom-out': case 'fit': return surface.value?.zoomKey(action) ?? false
    case 'next': case 'previous': {
      const dir = action === 'next' ? 1 : -1
      const own = props.steps[tab.value]
      const panel = tab.value === 'notes' ? notesPanel.value : tab.value === 'ask' ? askPanel.value : undefined
      return own ? own(dir) : panel ? panel.step(dir) : stepPassage(dir)
    }
    case 'leave':
      if (menu.value) return void (menu.value = null)
      if (alone.value) return void (alone.value = false)
      return leaveField(root.value) || sheet.fold(body.value)
    default: return step(action)
  }
})

const place = useReadingPlace(() => props.sourceId, () => !!props.focusSpanId, (page, offset) => void surface.value?.revealAt(page, offset))
const position = place.position
const { step, stepPassage } = useRoomSteps({
  structure: () => store.value.structure,
  spans: () => store.value.spans,
  order: () => order.value,
  surface: () => surface.value,
  section,
  position,
  stops: () => [...marks.value, ...(margin.value ? noteMarks(notes.value.notes) : [])],
  held: () => passage.value?.spanIds[0],
  showSpan,
})
function onPosition(at: PdfPosition): void {
  const was = position.value
  if (menu.value && was && (was.page !== at.page || Math.abs(was.offset - at.offset) > 4)) menu.value = null
  place.follow(at)
}

function load(): void {
  place.reset()
  dismiss()
  hold(null)
  for (const s of [notes.value, aids.value, aiText.value]) void s.load()
}
// At setup, before anything the parent asks of the room once it is mounted.
watch(() => props.sourceId, load, { immediate: true })
watch(tab, (id) => id === 'ask' && void reader.value.load(), { immediate: true })

// The inspector scrolls as one pane, so a new tab, or a new passage in the passage tab, starts at its top.
watch([tab, passage], ([id], [was]) => {
  if ((id !== was || id === 'passage') && top.value?.parentElement) top.value.parentElement.scrollTop = 0
})

defineExpose({ showSpan, show, reveal: (spanId: string) => surface.value?.reveal(spanId), goReference: (entry: ReferenceEntry) => surface.value?.goReference(entry) })
</script>

<template>
  <div ref="root" class="room" :class="{ alone }">
    <SourceSurface
      ref="surface"
      class="surface"
      :source-id="sourceId"
      :layers="layers"
      :marks="marks"
      :focus-span-id="focusSpanId"
      :storage-key="storageKey"
      :margin="margin"
      :alone="alone"
      :peek="sheet.peek.value"
      :inspector-label="leadTabs[0] ? `${leadTabs[0].short ?? leadTabs[0].label}, notes, Ask` : 'Notes and Ask'"
      @select="onSelect"
      @mark-click="onMark"
      @object="(e) => { onSpanOf(e); emit('object', e) }"
      @reference="(e) => { onSpanOf(e); emit('reference', e) }"
      @toggle-layer="toggleLayer"
      @section="section = $event"
      @position="onPosition"
    >
      <template #toolbar>
        <RoomTools ref="tools" :source-id="sourceId" :active-span-id="passage?.spanIds[0] ?? null" :position="position" :paged="store.mode === 'pdf'" :alone="alone" @open="(id, quote) => showSpan(id, quote, true)" @heading="(id) => surface?.goHeading(id)" @alone="alone = !alone" @help="help = true">
          <slot name="toolbar" />
        </RoomTools>
      </template>
      <template #switch><PButton class="whole" variant="ghost" icon="book" :aria-pressed="alone" aria-keyshortcuts="F" label="Read in the whole window" @click="alone = !alone" /></template>
      <template v-if="unplaced" #note><GroundNote :note="unplaced" @close="dismiss" /></template>
      <template #navigator-extra>
        <slot name="navigator-extra" />
        <NotationList :aids="aids" @span="showSpan" />
      </template>
      <template #margin="{ top: spanTop }">
        <NotesMargin :notes="notes.notes" :top="spanTop" :active="activeNote" @open="openNote" />
      </template>
      <template #inspector="{ object, reference }">
        <span ref="top" hidden />
        <RoomTabs v-model="tab" :groups="groups" :folded="layout === 'stacked' ? sheet.peek.value : null" @open="sheet.show" @toggle="sheet.toggle" />
        <div v-show="!sheet.peek.value" ref="body" class="sheet-body">
          <div v-show="tab === 'passage'">
            <slot name="passage" :passage="passage">
              <SourceInspector :selection="passage" :object="object" :reference="reference" :spans="store.spans" :outline="store.structure.outline" :title="store.source?.title" :figure-url="store.figureUrl" @span-link="showSpan">
                <template #empty><PassageHints /></template>
              </SourceInspector>
            </slot>
          </div>
          <NotesPanel v-show="tab === 'notes'" ref="notesPanel" v-model:composing="composing" v-model:active="activeNote" :store="notes" :passage="passage" :order="order" :place-of="placeOf"
            :run-id="sendable ? runId : null" @span="(id, quote) => (quote ? void ground(id, quote) : surface?.reveal(id))" />
          <AiTextPanel v-if="tab === 'ai-text'" :store="aiText" :marked="aiTextOn" @span="showSpan" @note="noteOn(null)" @mark="aiTextOn = !aiTextOn" />
          <AskPanel v-show="tab === 'ask'" ref="askPanel" v-model:question="question" :store="reader" :passage="passage" :span-info="spanInfo" @span="showSpan" @event="emit('event', $event)" @note="noteOn" />
          <div v-for="t in appTabs" v-show="tab === t.id" :key="t.id" class="pane"><slot :name="t.id" :passage="passage" /></div>
        </div>
      </template>
    </SourceSurface>
    <Teleport to="body">
      <SelectionMenu v-if="menu" :rect="menu.rect" :quote="menu.quote" :page="menu.page" :definitions="menu.definitions"
        @note="note" @ask="ask" @define="define" @ask-meaning="askMeaning" @span="showSpan" @close="menu = null" />
    </Teleport>
    <KeyHelp v-if="help" v-model:open="help" />
    <PaperPeek :host="root" :source-id="sourceId" @span="showSpan" @reference="(r) => surface?.goReference(r)" />
  </div>
</template>

<style scoped>
.room {
  position: relative;
  flex: 1;
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  min-width: 0;
}

/* Read: the page alone over the whole window, the app and the shell behind it; on a phone, the room with its views. */
.room.alone {
  position: fixed;
  inset: 0;
  z-index: 55;
  background: var(--pn-bg);
}

.whole[aria-pressed='true'] { color: var(--pn-ink); box-shadow: inset 0 -2px 0 var(--pn-ink); }

@media (prefers-reduced-motion: no-preference) {
  .room.alone { animation: pn-room-alone var(--pn-dur-2) var(--pn-ease); }
  @keyframes pn-room-alone { from { opacity: 0; } }
}

.surface { flex: 1; min-height: 0; }
.pane { padding: var(--pn-space-4); min-width: 0; }
</style>
