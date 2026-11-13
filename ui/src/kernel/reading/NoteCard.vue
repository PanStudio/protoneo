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
import type { Note } from './types'

const props = defineProps<{ note: Note; page: number | null; active: boolean; store: NotesStore; sendable?: boolean }>()
const emit = defineEmits<{ span: [spanId: string]; send: [] }>()
const noun = useSourceNoun()

const editing = ref(false)
const draft = ref('')
const confirming = ref(false)
const busy = ref(false)
const error = ref<string | null>(null)

const anchored = computed(() => props.note.anchor.span_ids[0] ?? null)
const edited = computed(() => props.note.updated_at !== props.note.created_at)
const day = computed(() => new Date(props.note.updated_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }))
const where = computed(() => [anchored.value ? (props.page === null ? 'here' : `p. ${props.page}`) : `whole ${noun()}`, day.value].join(' · '))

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
</script>

<template>
  <article class="card pn-card" :class="{ active }" :data-note="note.note_id">
    <POwn by="you" :label="edited ? 'Yours · edited' : 'Yours'" :meta="where">
      <template v-if="!editing && !confirming" #actions>
        <span class="acts">
          <PButton v-if="sendable" class="send" size="sm" variant="ghost" icon="send" label="Send to the panel" title="Send a copy into the run" @click="emit('send')">Send</PButton>
          <PButton class="tool" size="sm" variant="ghost" icon="edit" label="Edit" title="Edit" @click="edit" />
          <PButton class="tool" size="sm" variant="ghost" icon="trash" label="Delete" title="Delete" @click="confirming = true" />
        </span>
      </template>
      <button v-if="anchored && note.anchor.quote" type="button" class="quote" title="Show in the document" @click="emit('span', anchored)">
        <POwn by="source" inline>{{ note.anchor.quote }}</POwn>
      </button>
      <button v-else-if="anchored" type="button" class="quote plain" @click="emit('span', anchored)">Show the passage</button>
      <NoteEditor v-if="editing" v-model="draft" verb="Save" label="Edit note" :busy="busy" autofocus @submit="save" @cancel="editing = false" />
      <ReadingText v-else class="body" :text="note.body" />
    </POwn>
    <p v-if="error" class="err" role="alert">{{ error }}</p>
    <div v-if="confirming" class="confirm">
      <span class="ask">Delete this note?</span>
      <PButton size="sm" variant="ghost" @click="confirming = false">Keep</PButton>
      <PButton size="sm" variant="danger" :loading="busy" @click="remove">Delete</PButton>
    </div>
  </article>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  /* Scrolled to by j and k, clear of the inspector's sticky tabs. */
  scroll-margin-top: 96px;
  padding: var(--pn-space-3);
  transition: border-color var(--pn-dur-1) var(--pn-ease), box-shadow var(--pn-dur-1) var(--pn-ease);
}

.card.active {
  border-color: var(--pn-border-strong);
  box-shadow: var(--pn-shadow-sheet);
}

.acts {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin-block: -4px;
  opacity: 0.6;
  transition: opacity var(--pn-dur-1) var(--pn-ease);
}

.card:hover .acts,
.card:focus-within .acts,
.card.active .acts {
  opacity: 1;
}

.tool {
  width: var(--pn-control-height-sm);
  min-width: 0;
  padding: 0;
  justify-content: center;
}

.quote {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  margin-bottom: var(--pn-space-1);
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
  line-height: 1.4;
  text-align: left;
  cursor: pointer;
}

.quote:hover {
  color: var(--pn-text);
}

.quote.plain {
  color: var(--pn-accent);
  font-size: var(--pn-text-xs);
}

.quote.plain:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}

.body {
  font-size: var(--pn-text-md);
  line-height: 1.5;
}

.confirm {
  display: flex;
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
  .acts {
    opacity: 1;
  }
}
</style>
