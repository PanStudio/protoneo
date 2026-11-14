<script setup lang="ts">
// The reader's notes on this source, in reading order, with the composer for a
// new one on the passage in hand. Notes are private and never reach a model,
// unless the reader sends one into the run the room was opened from.
import { computed, defineAsyncComponent, nextTick, ref, shallowRef, watch } from 'vue'
import { useSourceNoun } from '../record/verify'
import { printed } from '../source/printed'
import { revealInPane } from '../source/reveal'
import { useSourceStore } from '../stores/source'
import PButton from '../ui/PButton.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PIcon from '../ui/PIcon.vue'
import POwn from '../ui/POwn.vue'
import NoteCard from './NoteCard.vue'
import NoteEditor from './NoteEditor.vue'
import { download, exportName, notesBySection, notesDocument, notesMarkdown, opening, type NotesDocument, type NotesExport, type NotesGroup } from './export'
import NotesPrint from './NotesPrint.vue'
import { problemText, type NotesStore } from './notes'
import { inReadingOrder } from './room'
import type { Note, Passage } from './types'

const props = defineProps<{
  store: NotesStore
  passage: Passage | null
  /** Document order of spans, for sorting notes as they appear. */
  order: ReadonlyMap<string, number>
  /** Where a passage sits, as a note's card names it ("p. 6", or "s:042" for a source without pages). */
  placeOf: (spanId: string) => string | null
  active: string | null
  /** The run the room was opened from; its chair can send a note into it. */
  runId?: string | null
}>()
const emit = defineEmits<{ span: [spanId: string, quote: string | null]; 'update:active': [noteId: string | null] }>()
// A dialog opened on demand, so it stays out of the room's first load.
const SendNote = defineAsyncComponent(() => import('./SendNote.vue'))
const composing = defineModel<boolean>('composing', { default: false })
const noun = useSourceNoun()

const draft = ref('')
const busy = ref(false)
const error = ref<string | null>(null)
// The passage is fixed when composing starts, so selecting more text to read on does not move the note.
const anchor = ref<Passage | null>(null)
const root = ref<HTMLElement | null>(null)
const sending = ref<Note | null>(null)
const source = computed(() => useSourceStore(props.store.sourceId))

const notes = computed(() => inReadingOrder(props.store.notes, props.order))
// Under the sections they sit in, as print and export have them; one plain list until the outline is known.
const groups = computed<(Omit<NotesGroup, 'title'> & { title: string | null })[]>(() => {
  const s = source.value
  if (!s.spans.length || !s.structure.outline.length) return [{ title: null, spanId: null, within: [], notes: notes.value }]
  return notesBySection(props.store.notes, s.spans, s.structure.outline, noun())
})
// A subsection names the section it is in when no notes above it have.
const opens = computed(() => opening(groups.value))

function exportContext(): NotesExport {
  const s = source.value
  return { title: s.source?.title || props.store.sourceId, sourceId: props.store.sourceId, noun: noun(), spans: s.spans, outline: s.structure.outline, exportedAt: new Date() }
}

function exportNotes(): void {
  const ctx = exportContext()
  download(exportName(ctx.title, ctx.sourceId), notesMarkdown(props.store.notes, ctx))
}

// The print view exists only while the browser prints; the class lets its sheet hide the app.
const printing = shallowRef<{ doc: NotesDocument; printed: string } | null>(null)
async function printNotes(): Promise<void> {
  const ctx = exportContext()
  printing.value = { doc: notesDocument(props.store.notes, ctx), printed: ctx.exportedAt.toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' }) }
  await nextTick()
  const html = document.documentElement
  const done = () => {
    html.classList.remove('pn-print-notes')
    printing.value = null
  }
  html.classList.add('pn-print-notes')
  window.addEventListener('afterprint', done, { once: true })
  window.print()
}

/** j and k: the next or previous note in reading order, shown in the document. */
function step(dir: 1 | -1): boolean {
  const list = notes.value
  if (!list.length) return false
  const at = list.findIndex((n) => n.note_id === props.active)
  const next = list[at < 0 ? (dir > 0 ? 0 : list.length - 1) : Math.min(list.length - 1, Math.max(0, at + dir))]!
  emit('update:active', next.note_id)
  const spanId = next.anchor.span_ids[0]
  if (spanId) emit('span', spanId, next.anchor.quote ?? null)
  return true
}

defineExpose({ step })

watch(composing, (on) => {
  if (!on) return
  anchor.value = props.passage?.spanIds.length ? props.passage : null
  error.value = null
}, { immediate: true })

async function save(body: string): Promise<void> {
  busy.value = true
  error.value = null
  try {
    const note = await props.store.add(anchor.value ?? { spanIds: [], quote: null, page: null }, body)
    draft.value = ''
    composing.value = false
    emit('update:active', note.note_id)
  } catch (cause) {
    error.value = problemText(cause)
  } finally {
    busy.value = false
  }
}

watch(() => props.active, (id) => {
  if (id) revealInPane(root.value?.querySelector(`[data-note="${CSS.escape(id)}"]`), 'nearest')
}, { flush: 'post' })

function excerpt(quote: string): string {
  return quote.length > 160 ? `${quote.slice(0, 159)}…` : quote
}
</script>

<template>
  <section ref="root" class="notes" aria-label="Your notes">
    <header class="top">
      <p class="lede"><PIcon name="lock" :size="14" /><span><b>Private to you.</b> {{ runId ? 'A note reaches the run only when you send it.' : 'Notes are never sent to a model.' }}</span></p>
      <span v-if="notes.length" class="count">{{ notes.length === 1 ? '1 note' : `${notes.length} notes` }}</span>
      <PButton v-if="store.notes.length" size="sm" variant="ghost" icon="document" title="Print your notes, or save them as a PDF" @click="printNotes">Print</PButton>
      <PButton v-if="store.notes.length" size="sm" variant="ghost" icon="export" title="Save your notes as a Markdown file" @click="exportNotes">Export</PButton>
      <PButton v-if="!composing && store.status === 'ready' && notes.length" size="sm" icon="plus" @click="composing = true">New note</PButton>
    </header>

    <div v-if="composing" class="compose">
      <p class="head">
        <span class="pn-sign pn-sign--ink" aria-hidden="true" />
        <span class="who">New note</span>
        <span class="meta">{{ anchor ? (placeOf(anchor.spanIds[0]!) ?? 'a passage') : `whole ${noun()}` }}</span>
      </p>
      <p v-if="anchor?.quote" class="on"><POwn by="source" inline>{{ excerpt(anchor.quote) }}</POwn></p>
      <p v-else-if="anchor" class="on plain">On the passage in hand.</p>
      <p v-else class="on plain">On the whole {{ noun() }}. Select text first to note on a passage.</p>
      <NoteEditor v-model="draft" verb="Save note" label="Note" placeholder="Your note" :busy="busy" autofocus @submit="save" @cancel="composing = false">
        <template v-if="anchor" #extra>
          <PButton size="sm" variant="ghost" @click="anchor = null">Whole {{ noun() }}</PButton>
        </template>
      </NoteEditor>
      <p v-if="error" class="err" role="alert">{{ error }}</p>
    </div>

    <PSkeleton v-if="store.status === 'loading' || store.status === 'idle'" class="state" :lines="3" />
    <PEmpty v-else-if="store.status === 'unavailable'" class="state" title="Notes are not available yet">This server does not store notes yet.</PEmpty>
    <PEmpty v-else-if="store.status === 'error'" class="state" title="Could not load your notes" tone="bad">
      {{ store.error }}
      <template #actions><PButton @click="store.load()">Try again</PButton></template>
    </PEmpty>
    <PEmpty v-else-if="!notes.length && !composing" class="state" title="No notes yet" icon="note">
      Select a passage and choose Note<span class="keyed"> or press <kbd>N</kbd></span>, or note on the whole {{ noun() }}. Each note stays in the margin of the page it was written on.
      <template #actions><PButton size="sm" icon="plus" @click="composing = true">Write a note</PButton></template>
    </PEmpty>
    <!-- A long list moves to a virtualized list once the kernel has one. -->
    <div v-if="notes.length" class="list">
      <section v-for="(g, i) in groups" :key="g.spanId ?? g.title ?? ''" class="group" :aria-label="g.title ?? undefined">
        <h3 v-if="g.title" :class="['section', { heading: g.spanId }]">
          <span class="title"><span v-for="h in opens[i]" :key="h.spanId" :class="['under', { caps: printed(h.title).caps }]">{{ printed(h.title).text }}</span><span :class="{ caps: g.spanId && printed(g.title).caps }">{{ g.spanId ? printed(g.title).text : g.title }}</span></span>
          <span class="n pn-num">{{ g.notes.length }}</span>
        </h3>
        <NoteCard
          v-for="n in g.notes"
          :key="n.note_id"
          :note="n"
          :place="n.anchor.span_ids[0] ? placeOf(n.anchor.span_ids[0]) : null"
          :active="n.note_id === active"
          :store="store"
          :sendable="!!runId"
          @span="(id, quote) => { emit('update:active', n.note_id); emit('span', id, quote) }"
          @send="sending = n"
        />
      </section>
    </div>
    <SendNote
      v-if="sending && runId"
      :open="true"
      :note="sending"
      :run-id="runId"
      :source-id="store.sourceId"
      :send="store.send"
      @update:open="(on) => !on && (sending = null)"
    />
    <Teleport to="body">
      <NotesPrint v-if="printing" :doc="printing.doc" :noun="noun()" :printed="printing.printed" />
    </Teleport>
  </section>
</template>

<style scoped>
.notes {
  container: notes / inline-size;
  display: flex;
  flex-direction: column;
}

.top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-1);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-2) var(--pn-space-4);
}

.count {
  margin-right: auto;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  font-weight: 500;
}

/* The privacy line sits under the actions, on one line of its own. */
.lede {
  order: 1;
  flex-basis: 100%;
  display: flex;
  align-items: flex-start;
  gap: var(--pn-space-2);
  margin: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  line-height: 1.4;
}

.lede b {
  color: var(--pn-text-muted);
  font-weight: 550;
}

.lede :deep(.pn-icon) {
  margin-top: 2px;
}

/* Writing a note happens on your ground, in ink. */
.compose {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin: 0 var(--pn-space-3) var(--pn-space-3);
  padding: var(--pn-space-3);
  border-radius: var(--pn-radius-md);
  background: var(--pn-ink-ground);
  box-shadow: inset 0 0 0 1px var(--pn-ink-line);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  column-gap: var(--pn-space-2);
  margin: 0;
}

.who {
  color: var(--pn-ink);
  font: 600 var(--pn-label-size) / 1.2 var(--pn-font);
}

.meta {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.on {
  margin: 0;
  padding-left: var(--pn-space-2);
  border-left: 1.5px solid var(--pn-own-source);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
  line-height: 1.4;
}

.on.plain {
  padding-left: 0;
  border-left: 0;
  font-size: var(--pn-text-sm);
}

.list {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  padding: var(--pn-space-1) var(--pn-space-3) var(--pn-space-4);
}

.group {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

/* A section of the source, named the way its outline names it, over the notes in it. */
.section {
  display: flex;
  align-items: last baseline;
  gap: var(--pn-space-2);
  margin: 0;
  padding: 0 var(--pn-space-1) var(--pn-space-1);
  border-bottom: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
  font: 600 var(--pn-text-xs) / 1.3 var(--pn-font);
}

.section .title {
  flex: 1;
  min-width: 0;
}

/* A heading is the source's own words, set as the outline sets it. */
.section.heading .title {
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.3 var(--pn-font-source);
}

.section .under {
  display: block;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.section .caps {
  font-variant-caps: small-caps;
  letter-spacing: 0.02em;
}

.section .n {
  color: var(--pn-text-faint);
  font-weight: 500;
}

.state {
  margin: var(--pn-space-3) var(--pn-space-4);
}

/* A touch screen has no keys to name. */
@media (pointer: coarse) {
  .keyed {
    display: none;
  }
}

.err {
  margin: var(--pn-space-2) 0 0;
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
