<script setup lang="ts">
// The reader's notes on this source, in reading order, with the composer for a
// new one on the passage in hand. Notes are private and never reach a model,
// unless the reader sends one into the run the room was opened from.
import { computed, ref, watch } from 'vue'
import { useSourceNoun } from '../record/verify'
import { useSourceStore } from '../stores/source'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import POwn from '../ui/POwn.vue'
import NoteCard from './NoteCard.vue'
import NoteEditor from './NoteEditor.vue'
import { download, exportName, notesMarkdown } from './export'
import { problemText, type NotesStore } from './notes'
import { inReadingOrder } from './room'
import SendNote from './SendNote.vue'
import type { Note, Passage } from './types'

const props = defineProps<{
  store: NotesStore
  passage: Passage | null
  /** Document order of spans, for sorting notes as they appear. */
  order: ReadonlyMap<string, number>
  pageOf: (spanId: string) => number | null
  active: string | null
  /** The run the room was opened from; its chair can send a note into it. */
  runId?: string | null
}>()
const emit = defineEmits<{ span: [spanId: string]; 'update:active': [noteId: string | null] }>()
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

function exportNotes(): void {
  const s = source.value
  const title = s.source?.title || props.store.sourceId
  const text = notesMarkdown(props.store.notes, { title, sourceId: props.store.sourceId, noun: noun(), spans: s.spans, outline: s.structure.outline, exportedAt: new Date() })
  download(exportName(title, props.store.sourceId), text)
}

/** j and k: the next or previous note in reading order, shown in the document. */
function step(dir: 1 | -1): boolean {
  const list = notes.value
  if (!list.length) return false
  const at = list.findIndex((n) => n.note_id === props.active)
  const next = list[at < 0 ? (dir > 0 ? 0 : list.length - 1) : Math.min(list.length - 1, Math.max(0, at + dir))]!
  emit('update:active', next.note_id)
  const spanId = next.anchor.span_ids[0]
  if (spanId) emit('span', spanId)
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
  if (id) root.value?.querySelector(`[data-note="${CSS.escape(id)}"]`)?.scrollIntoView?.({ block: 'nearest' })
}, { flush: 'post' })

function excerpt(quote: string): string {
  return quote.length > 160 ? `${quote.slice(0, 159)}…` : quote
}
</script>

<template>
  <section ref="root" class="notes" aria-label="Your notes">
    <header class="top">
      <p class="pn-faint lede">{{ runId ? 'Private to you. A note reaches the run only when you send it.' : 'Private to you. Notes are never sent to a model.' }}</p>
      <PButton v-if="store.notes.length" variant="ghost" icon="export" title="Save your notes as a Markdown file" @click="exportNotes">Export</PButton>
      <PButton v-if="!composing && store.status === 'ready'" icon="plus" @click="composing = true">New note</PButton>
    </header>

    <div v-if="composing" class="compose">
      <POwn by="you" label="New note" :meta="anchor ? (anchor.page === null ? undefined : `p. ${anchor.page}`) : `whole ${noun()}`">
        <p v-if="anchor?.quote" class="on"><POwn by="source" inline>{{ excerpt(anchor.quote) }}</POwn></p>
        <p v-else-if="anchor" class="on pn-faint">On the passage in hand.</p>
        <p v-else class="on pn-faint">On the whole {{ noun() }}. Select text first to note on a passage.</p>
        <NoteEditor v-model="draft" verb="Save note" label="Note" placeholder="Your note" :busy="busy" autofocus @submit="save" @cancel="composing = false">
          <template v-if="anchor" #extra>
            <PButton size="sm" variant="ghost" @click="anchor = null">Whole {{ noun() }}</PButton>
          </template>
        </NoteEditor>
      </POwn>
      <p v-if="error" class="err" role="alert">{{ error }}</p>
    </div>

    <p v-if="store.status === 'loading' || store.status === 'idle'" class="state pn-faint">Loading notes.</p>
    <PEmpty v-else-if="store.status === 'unavailable'" class="state" title="Notes are not available yet">This server does not store notes yet.</PEmpty>
    <PEmpty v-else-if="store.status === 'error'" class="state" title="Could not load your notes" tone="bad">
      {{ store.error }}
      <template #actions><PButton @click="store.load()">Try again</PButton></template>
    </PEmpty>
    <PEmpty v-else-if="!notes.length && !composing" class="state" title="No notes yet">
      Select a passage and press N, or start one here.
    </PEmpty>
    <!-- A long list moves to a virtualized list once the kernel has one. -->
    <NoteCard
      v-for="n in notes"
      :key="n.note_id"
      :note="n"
      :page="n.anchor.span_ids[0] ? pageOf(n.anchor.span_ids[0]) : null"
      :active="n.note_id === active"
      :store="store"
      :sendable="!!runId"
      @span="(id) => { emit('update:active', n.note_id); emit('span', id) }"
      @send="sending = n"
    />
    <SendNote
      v-if="sending && runId"
      :open="true"
      :note="sending"
      :run-id="runId"
      :source-id="store.sourceId"
      :send="store.send"
      @update:open="(on) => !on && (sending = null)"
    />
  </section>
</template>

<style scoped>
.notes {
  display: flex;
  flex-direction: column;
}

.top {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
}

.lede {
  flex: 1;
  margin: 0;
  font-size: var(--pn-text-sm);
}

.compose {
  padding: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-surface-muted);
}

.on {
  margin: 0 0 var(--pn-space-2);
  font-size: var(--pn-text-md);
  line-height: 1.45;
}

.state {
  margin: var(--pn-space-4) var(--pn-space-3);
}

.err {
  margin: var(--pn-space-2) 0 0;
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
