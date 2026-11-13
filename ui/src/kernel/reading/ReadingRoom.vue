<script setup lang="ts">
// The reading room: one source to read, annotate and ask, before, during and
// after a run. It wraps the source surface. The navigator gains notation and
// terms, the inspector becomes Passage · Notes · Ask, the reader's notes sit in
// the margin when the page has room (gutter marks when not), and single keys
// move through sections, figures, and the notes or answers on show. The room
// reopens where the reader left off.
import { computed, defineAsyncComponent, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import { useSourceNoun } from '../record/verify'
import type { ObjectEntry, ReferenceEntry } from '../source/adapters'
import type { PassageSelection, SourceLayer, SpanMark } from '../source/layers'
import type { PdfPosition } from '../source/PdfPane.vue'
import SourceInspector from '../source/SourceInspector.vue'
import SourceSearch from '../source/SourceSearch.vue'
import SourceSurface from '../source/SourceSurface.vue'
import { useSurfaceLayout } from '../source/surfaceLayout'
import { useSourceStore } from '../stores/source'
import PButton from '../ui/PButton.vue'
import { useAidsStore } from './aids'
import { AI_TEXT_LAYER, aiTextMarks, useAiTextStore } from './aitext'
import AskPanel from './AskPanel.vue'
import { useRoomKeys, type RoomAction } from './keys'
import NotationList from './NotationList.vue'
import { useNotesStore } from './notes'
import NotesMargin from './NotesMargin.vue'
import NotesPanel from './NotesPanel.vue'
import PassageHints from './PassageHints.vue'
import { useReaderStore } from './reader'
import { useReadingPlace } from './place'
import ReadingProgress from './ReadingProgress.vue'
import RoomTabs from './RoomTabs.vue'
import { noteMarks, NOTES_LAYER, notesLayerOn, saveNotesLayer, stepHeading, stepObject } from './room'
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
    /** App tabs after the room's own, each filled by a slot of the same id. */
    tabs?: readonly { id: string; label: string }[]
    /** Names the app's row of tabs, beside the room's own row named for the source. */
    tabsLabel?: string
  }>(),
  { focusSpanId: null, storageKey: undefined, runId: null, sendable: true, tabs: () => [], tabsLabel: 'Run' },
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

const noun = useSourceNoun()
const store = computed(() => useSourceStore(props.sourceId))
const notes = computed(() => useNotesStore(props.sourceId))
const reader = computed(() => useReaderStore(props.sourceId, props.runId))
const aids = computed(() => useAidsStore(props.sourceId))
const aiText = computed(() => useAiTextStore(props.sourceId))

const root = ref<HTMLElement | null>(null)
const surface = ref<InstanceType<typeof SourceSurface> | null>(null)
const search = ref<InstanceType<typeof SourceSearch> | null>(null)
const askPanel = ref<InstanceType<typeof AskPanel> | null>(null)
const notesPanel = ref<InstanceType<typeof NotesPanel> | null>(null)
const top = ref<HTMLElement | null>(null)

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
let lastObject = -1

const { width, layout } = useSurfaceLayout(root)
// The page keeps a comfortable size; the margin opens only when there is room beside it.
const docWidth = computed(() => (alone.value || layout.value === 'tabs' || layout.value === 'stacked' ? width.value : width.value - (layout.value === 'wide' ? 680 : 420)))
// Only a note whose passage has a box on a page can sit in the margin; the rest live in the Notes tab.
const placeable = computed(() => notes.value.notes.some((n) => !!spanById.value.get(n.anchor.span_ids[0] ?? '')?.locator.bbox))
const margin = computed(() => (notesOn.value && placeable.value && store.value.mode === 'pdf' && docWidth.value >= 980 ? MARGIN : 0))

const aiPassages = computed(() => aiText.value.report?.passages ?? [])
const layers = computed<SourceLayer[]>(() => [
  ...props.layers,
  { id: NOTES_LAYER, label: 'Your notes', on: notesOn.value, count: notes.value.notes.length },
  ...(aiPassages.value.length ? [{ id: AI_TEXT_LAYER, label: 'AI-typical passages', on: aiTextOn.value, count: aiPassages.value.length }] : []),
])
const marks = computed(() => [
  ...props.marks,
  ...(margin.value ? [] : noteMarks(notes.value.notes)),
  ...(aiTextOn.value ? aiTextMarks(aiPassages.value) : []),
])

const spanById = computed(() => new Map(store.value.spans.map((s) => [s.spanId, s])))
const order = computed(() => new Map(store.value.spans.map((s, i) => [s.spanId, i])))
const pageOf = (spanId: string) => spanById.value.get(spanId)?.locator.page ?? null
const spanInfo = (id: string, s = spanById.value.get(id)) => (s ? { page: s.locator.page, label: `s:${String(s.seq).padStart(3, '0')}` } : null)
/** Where a note sits, in the words its card shows: the page, or the span's own label where there are no pages. */
const placeOf = (id: string, s = spanInfo(id)) => (s ? (s.page === null ? s.label : `p. ${s.page}`) : null)

const rowLabel = computed(() => noun().replace(/^./, (c) => c.toUpperCase()))
const tabList = computed(() => [
  { id: 'passage', label: 'Passage' },
  { id: 'notes', label: 'Notes', count: notes.value.notes.length || null },
  { id: 'ask', label: `Ask the ${noun()}` },
  { id: 'ai-text', label: 'AI text' },
  ...props.tabs,
])

function show(id: string): void {
  tab.value = id
  surface.value?.showInspectorTab()
}

function hold(next: PassageSelection | null): void {
  passage.value = next
  menu.value = null
}

function selectionRect(): DOMRect | null {
  const range = window.getSelection()?.rangeCount ? window.getSelection()!.getRangeAt(0) : null
  const rect = range?.getBoundingClientRect()
  return rect && rect.width + rect.height > 0 ? rect : null
}

function onSelect(next: PassageSelection): void {
  hold(next)
  emit('select', next)
  const rect = next.quote ? selectionRect() : null
  if (rect) menu.value = { rect, quote: next.quote, page: next.page, definitions: null }
  if (tab.value !== 'notes' && tab.value !== 'ask') tab.value = 'passage'
}

function onMark(mark: SpanMark): void {
  if (mark.layer === NOTES_LAYER) return openNote(mark.id.slice('note:'.length), false)
  if (mark.layer === AI_TEXT_LAYER) {
    hold({ spanIds: [mark.spanId], quote: null, page: pageOf(mark.spanId) })
    return show('ai-text')
  }
  hold({ spanIds: [mark.spanId], quote: null, page: pageOf(mark.spanId) })
  emit('mark-click', mark)
}

function onSpanOf(entry: { span_id?: string | null; caption_span_id?: string | null } | null): void {
  const spanId = entry ? (entry.span_id ?? entry.caption_span_id ?? null) : null
  if (spanId) hold({ spanIds: [spanId], quote: null, page: pageOf(spanId) })
}

/** Moves the page to a span and puts it in hand, as a click on it would. */
function showSpan(spanId: string, quote: string | null = null): void {
  hold({ spanIds: [spanId], quote, page: pageOf(spanId) })
  surface.value?.reveal(spanId)
}

function openNote(noteId: string, reveal = true): void {
  activeNote.value = noteId
  show('notes')
  const spanId = notes.value.notes.find((n) => n.note_id === noteId)?.anchor.span_ids[0]
  if (spanId && reveal) surface.value?.reveal(spanId)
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

function step(action: RoomAction): boolean {
  const dir = action.startsWith('next') ? 1 : -1
  if (action.endsWith('section')) {
    const heading = stepHeading(store.value.structure.outline, section.value, dir)
    if (heading) surface.value?.goHeading(heading.span_id)
    return !!heading
  }
  const objects = store.value.structure.objects
  const at = stepObject(objects, position.value?.page ?? 1, lastObject, dir)
  const entry = at === null ? undefined : objects[at]
  if (at === null || !entry) return false
  lastObject = at
  surface.value?.goObject(entry)
  return true
}

useRoomKeys(() => !!root.value?.offsetParent, (action) => {
  switch (action) {
    case 'search': return void search.value?.focus()
    case 'note': return note()
    case 'ask': return void ask()
    case 'define': return define()
    case 'alone': return void (alone.value = !alone.value)
    case 'help': return void (help.value = true)
    case 'next': case 'previous': {
      const panel = tab.value === 'notes' ? notesPanel.value : tab.value === 'ask' ? askPanel.value : undefined
      return panel ? panel.step(action === 'next' ? 1 : -1) : step(action === 'next' ? 'next-section' : 'previous-section')
    }
    case 'leave':
      if (menu.value) return void (menu.value = null)
      if (alone.value) return void (alone.value = false)
      return false
    default: return step(action)
  }
})

const place = useReadingPlace(() => props.sourceId, () => !!props.focusSpanId, (page, offset) => void surface.value?.revealAt(page, offset))
const position = place.position
function onPosition(at: PdfPosition): void {
  const was = position.value
  if (menu.value && was && (was.page !== at.page || Math.abs(was.offset - at.offset) > 4)) menu.value = null
  place.follow(at)
}

function load(): void {
  place.reset()
  hold(null)
  void notes.value.load()
  void aids.value.load()
  void aiText.value.load()
}
onMounted(load)
watch(() => props.sourceId, load)
watch(tab, (id) => id === 'ask' && void reader.value.load(), { immediate: true })

// The inspector scrolls as one pane, so a new tab, or a new passage in the passage tab, starts at its top.
watch([tab, passage], ([id], [was]) => {
  if ((id !== was || id === 'passage') && top.value?.parentElement) top.value.parentElement.scrollTop = 0
})

defineExpose({ showSpan, show, reveal: (spanId: string) => surface.value?.reveal(spanId) })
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
      @select="onSelect"
      @mark-click="onMark"
      @object="(e) => { onSpanOf(e); emit('object', e) }"
      @reference="(e) => { onSpanOf(e); emit('reference', e) }"
      @toggle-layer="toggleLayer"
      @section="section = $event"
      @position="onPosition"
    >
      <template #toolbar>
        <span class="tools">
          <SourceSearch ref="search" class="find" :source-id="sourceId" :active-span-id="passage?.spanIds[0] ?? null" @open="showSpan" />
          <ReadingProgress v-if="position" :position="position" :source-id="sourceId" />
          <PButton class="keyed" variant="ghost" :aria-pressed="alone" title="Focus (F)" @click="alone = !alone">{{ alone ? 'Leave focus' : 'Focus' }}</PButton>
          <PButton class="keyed" variant="ghost" label="Reading keys (?)" @click="help = true">?</PButton>
          <slot name="toolbar" />
        </span>
      </template>
      <template #navigator-extra>
        <slot name="navigator-extra" />
        <NotationList :aids="aids" @span="showSpan" />
      </template>
      <template #margin="{ top: spanTop }">
        <NotesMargin :notes="notes.notes" :top="spanTop" :active="activeNote" @open="openNote" />
      </template>
      <template #inspector="{ selection, object, reference }">
        <span ref="top" hidden />
        <RoomTabs v-model="tab" :tabs="tabList" :rows="tabs.length ? [rowLabel, tabsLabel] : null" />
        <div v-show="tab === 'passage'">
          <slot name="passage" :passage="passage">
            <SourceInspector :selection="selection" :object="object" :reference="reference" :spans="store.spans" :figure-url="store.figureUrl" @span-link="showSpan">
              <template #empty><PassageHints /></template>
            </SourceInspector>
          </slot>
        </div>
        <NotesPanel
          v-show="tab === 'notes'"
          ref="notesPanel"
          v-model:composing="composing"
          v-model:active="activeNote"
          :store="notes"
          :passage="passage"
          :order="order"
          :place-of="placeOf"
          :run-id="sendable ? runId : null"
          @span="(id) => surface?.reveal(id)"
        />
        <AiTextPanel v-if="tab === 'ai-text'" :store="aiText" @span="showSpan" />
        <AskPanel v-show="tab === 'ask'" ref="askPanel" v-model:question="question" :store="reader" :passage="passage" :span-info="spanInfo" @span="showSpan" @event="emit('event', $event)" />
        <div v-for="t in tabs" v-show="tab === t.id" :key="t.id" class="pane"><slot :name="t.id" :passage="passage" /></div>
      </template>
    </SourceSurface>
    <Teleport to="body">
      <SelectionMenu
        v-if="menu"
        :rect="menu.rect"
        :quote="menu.quote"
        :page="menu.page"
        :definitions="menu.definitions"
        @note="note"
        @ask="ask"
        @define="define"
        @ask-meaning="askMeaning"
        @span="showSpan"
        @close="menu = null"
      />
    </Teleport>
    <KeyHelp v-if="help" v-model:open="help" />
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

.surface {
  flex: 1;
  min-height: 0;
}

.pane {
  padding: var(--pn-space-4);
  min-width: 0;
}

.tools {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-width: 0;
}

.find {
  flex: 0 1 260px;
  min-width: 120px;
}

/* A phone has the search and the place; keys and focus need a keyboard and room. */
@container surface (max-width: 639px) {
  .find {
    flex: 1 1 auto;
    min-width: 0;
  }

  .keyed {
    display: none;
  }
}
</style>
