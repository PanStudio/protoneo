<script setup lang="ts">
// One of the reader's notes: the source's words it hangs on, then the note in
// the reader's own ink. Edits and deletes happen in place.
import { computed, ref } from 'vue'
import { useSourceNoun } from '../record/verify'
import POwn from '../ui/POwn.vue'
import PButton from '../ui/PButton.vue'
import NoteEditor from './NoteEditor.vue'
import ReadingText from './ReadingText.vue'
import { problemText, type NotesStore } from './notes'
import { tickTask } from './room'
import type { Note } from './types'

const props = defineProps<{ note: Note; place: string | null; active: boolean; store: NotesStore; sendable?: boolean }>()
const emit = defineEmits<{ span: [spanId: string, quote: string | null]; send: [] }>()
const noun = useSourceNoun()

const editing = ref(false)
const draft = ref('')
const confirming = ref(false)
const busy = ref(false)
const error = ref<string | null>(null)

const anchored = computed(() => props.note.anchor.span_ids[0] ?? null)
const edited = computed(() => props.note.updated_at !== props.note.created_at)
const day = computed(() => new Date(props.note.updated_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }))
const where = computed(() => [anchored.value ? (props.place ?? 'a passage') : `whole ${noun()}`, day.value].join(' · '))

function edit(): void {
  draft.value = props.note.body
  error.value = null
  editing.value = true
}

async function act(run: () => Promise<void>): Promise<void> {
  busy.value = true
  error.value = null
  try {
    await run()
  } catch (cause) {
    error.value = problemText(cause)
  } finally {
    busy.value = false
  }
}

const save = (body: string) =>
  act(async () => {
    await props.store.update(props.note.note_id, body)
    editing.value = false
  })
const remove = () => act(() => props.store.remove(props.note.note_id))
const tick = (n: number) => act(() => props.store.update(props.note.note_id, tickTask(props.note.body, n)))
</script>

<template>
  <article class="card pn-yours" :class="{ active }" :data-note="note.note_id">
    <header class="head">
      <span class="pn-sign pn-sign--ink" aria-hidden="true" />
      <span class="who">{{ edited ? 'Your note · edited' : 'Your note' }}</span>
      <span class="meta">{{ where }}</span>
      <span v-if="!editing && !confirming" class="acts">
        <PButton v-if="sendable" class="send" size="sm" variant="ghost" icon="send" label="Send to the panel" title="Send a copy into the run" @click="emit('send')">Send</PButton>
        <PButton class="tool" size="sm" variant="ghost" icon="edit" label="Edit" title="Edit" @click="edit" />
        <PButton class="tool" size="sm" variant="ghost" icon="trash" label="Delete" title="Delete" @click="confirming = true" />
      </span>
    </header>
    <button v-if="anchored && note.anchor.quote" type="button" class="quote" title="Show in the document" @click="emit('span', anchored, note.anchor.quote ?? null)">
      <POwn by="source" inline>{{ note.anchor.quote }}</POwn>
    </button>
    <button v-else-if="anchored" type="button" class="quote plain" @click="emit('span', anchored, note.anchor.quote ?? null)">Show the passage</button>
    <NoteEditor v-if="editing" v-model="draft" verb="Save" label="Edit note" :busy="busy" autofocus @submit="save" @cancel="editing = false" />
    <ReadingText v-else class="body" :text="note.body" tickable @tick="tick" />
    <p v-if="error" class="err" role="alert">{{ error }}</p>
    <div v-if="confirming" class="confirm">
      <span class="ask">Delete this note? It cannot be brought back.</span>
      <PButton size="sm" variant="ghost" @click="confirming = false">Keep</PButton>
      <PButton size="sm" variant="danger" :loading="busy" @click="remove">Delete</PButton>
    </div>
  </article>
</template>

<style scoped>
/* Your note is ink: raised, with a solid ink rule down its left edge. */
.card {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  /* Scrolled to by j and k, clear of the inspector's sticky tabs. */
  scroll-margin-top: 96px;
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-3) calc(var(--pn-space-3) + 3px);
  transition: box-shadow var(--pn-dur-1) var(--pn-ease);
}

.card::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  border-radius: var(--pn-radius-md) 0 0 var(--pn-radius-md);
  background: var(--pn-ink);
}

.card.active {
  box-shadow:
    inset 0 0 0 1px var(--pn-ink-line),
    var(--pn-shadow-sheet);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  column-gap: var(--pn-space-2);
  min-height: var(--pn-control-height-sm);
}

.who {
  color: var(--pn-ink);
  font: 600 var(--pn-label-size) / 1.2 var(--pn-font);
}

.meta {
  min-width: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.acts {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin: -4px -4px -4px auto;
}

/* The icons stay quiet until the card is in hand; a word keeps its full contrast. */
.acts .tool {
  opacity: 0.6;
  transition: opacity var(--pn-dur-1) var(--pn-ease);
}

.card:hover .tool,
.card:focus-within .tool,
.card.active .tool {
  opacity: 1;
}

.tool {
  width: var(--pn-control-height-sm);
  min-width: 0;
  padding: 0;
  justify-content: center;
}

/* The words the note hangs on, on paper: the source's face, its own edge. */
.quote {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  padding: 0 0 0 var(--pn-space-2);
  border: 0;
  border-left: 1.5px solid var(--pn-own-source);
  background: none;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
  line-height: 1.45;
  text-align: left;
  cursor: pointer;
}

.quote:hover {
  color: var(--pn-text);
}

.quote.plain {
  border-left: 0;
  padding: 0;
  color: var(--pn-ink);
  font-size: var(--pn-text-xs);
}

.quote.plain:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}

.body {
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  line-height: 1.5;
}

.confirm {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-1);
  padding-top: var(--pn-space-2);
  border-top: 1px solid var(--pn-border);
}

.ask {
  margin-right: auto;
  font-size: var(--pn-text-sm);
}

.err {
  margin: 0;
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

@media (pointer: coarse) {
  .acts .tool {
    opacity: 1;
  }
}
</style>
