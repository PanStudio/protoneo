<script setup lang="ts">
// Asking the source. One conversation at a time; it belongs to this source and,
// opened from a run, may also cite that run's record. Questions can hang on the
// passage in hand, which the reader then reads first.
import { computed, nextTick, ref, watch } from 'vue'
import { useSourceNoun } from '../record/verify'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import ExchangeView from './ExchangeView.vue'
import NoteEditor from './NoteEditor.vue'
import type { ReaderStore } from './reader'
import type { Anchor, Passage } from './types'

const props = defineProps<{
  store: ReaderStore
  passage: Passage | null
  spanInfo: (spanId: string) => { page: number | null; label: string } | null
}>()
const emit = defineEmits<{ span: [spanId: string]; event: [eventId: string] }>()
const question = defineModel<string>('question', { default: '' })
const noun = useSourceNoun()

const tail = ref<HTMLElement | null>(null)
const thread = ref<HTMLElement | null>(null)
/** The answer j and k last moved to. */
const current = ref<string | null>(null)
const editor = ref<InstanceType<typeof NoteEditor> | null>(null)
const detached = ref(false)

const anchor = computed(() => (detached.value || !props.passage?.spanIds.length ? null : props.passage))
const asking = computed(() => !!props.store.live && !props.store.live.finished)
const exchanges = computed(() => props.store.current?.exchanges ?? [])
const suggestions = computed(() => [
  `What does the ${noun()} claim, in brief?`,
  'What data and methods support the main result?',
  `What limitations does the ${noun()} state?`,
])

watch(() => props.passage, () => (detached.value = false))
watch(() => props.store.current?.conversation_id, () => (current.value = null))

function excerpt(text: string): string {
  return text.length > 140 ? `${text.slice(0, 139)}…` : text
}

async function ask(text: string, about: Passage | null = anchor.value): Promise<void> {
  question.value = ''
  void follow()
  await props.store.ask(text, about)
}

function again(text: string, was: Anchor): void {
  void ask(text, was.span_ids.length ? { spanIds: was.span_ids, quote: was.quote ?? null, page: null } : null)
}

async function follow(): Promise<void> {
  await nextTick()
  tail.value?.scrollIntoView?.({ block: 'end' })
}

function pick(event: Event): void {
  const id = (event.target as HTMLSelectElement).value
  if (id) void props.store.open(id)
  else props.store.startOver()
}

watch([() => props.store.live?.draft.length, () => props.store.live?.unstated], () => void follow())

/** j and k: the next or previous answer in the conversation. */
function step(dir: 1 | -1): boolean {
  const ids = exchanges.value.map((e) => e.exchange_id)
  if (!ids.length) return false
  const at = current.value ? ids.indexOf(current.value) : -1
  const id = ids[at < 0 ? (dir > 0 ? 0 : ids.length - 1) : Math.min(ids.length - 1, Math.max(0, at + dir))]!
  current.value = id
  thread.value?.querySelector(`[data-exchange="${CSS.escape(id)}"]`)?.scrollIntoView?.({ block: 'start' })
  return true
}

defineExpose({ focus: () => editor.value?.focus(), step })
</script>

<template>
  <section class="ask" :aria-label="`Ask the ${noun()}`">
    <p v-if="store.status === 'loading' || store.status === 'idle'" class="state pn-faint">Loading.</p>
    <PEmpty v-else-if="store.status === 'unavailable'" class="state" title="Asking is not available yet">This server does not answer questions yet.</PEmpty>
    <PEmpty v-else-if="store.status === 'error'" class="state" title="Could not reach the reader" tone="bad">{{ store.error }}</PEmpty>
    <PEmpty v-else-if="!store.info?.available" class="state" title="No reader is set up">
      Asking needs a model in the reader seat of the lineup.
      <span v-if="store.info?.detail" class="detail pn-faint">{{ store.info.detail }}</span>
      <template #actions><PButton to="/settings/models">Open model settings</PButton></template>
    </PEmpty>

    <template v-else>
      <header class="top">
        <select class="pn-input pick" aria-label="Conversation" :value="store.current?.conversation_id ?? ''" :disabled="asking" @change="pick">
          <option value="">New conversation</option>
          <option v-for="c in store.conversations" :key="c.conversation_id" :value="c.conversation_id">
            {{ c.title || 'Untitled' }} · {{ c.exchange_count }}
          </option>
        </select>
        <PButton v-if="store.current" variant="ghost" icon="plus" :disabled="asking" @click="store.startOver()">New</PButton>
      </header>
      <p class="lede pn-faint">
        Answers cite the {{ noun() }}, and every quote is checked against it.<template v-if="store.runId"> This conversation may also cite the run's record.</template>
      </p>

      <!-- A long thread moves to a virtualized list once the kernel has one. -->
      <div ref="thread" class="thread">
        <ExchangeView
          v-for="e in exchanges"
          :key="e.exchange_id"
          :class="{ current: e.exchange_id === current }"
          :aria-current="e.exchange_id === current || undefined"
          :exchange="e"
          :span-info="spanInfo"
          @span="emit('span', $event)"
          @event="emit('event', $event)"
          @again="again"
        />
        <ExchangeView v-if="store.live" :exchange="store.live.exchange" :live="store.live" :span-info="spanInfo" @stop="store.stop()" />
      </div>

      <div v-if="!exchanges.length && !store.live" class="starts">
        <p class="pn-label">Start with</p>
        <button v-for="s in suggestions" :key="s" type="button" class="start" @click="ask(s)">{{ s }}</button>
      </div>

      <p v-if="store.askError" class="err" role="alert">{{ store.askError }}</p>

      <div class="compose">
        <p v-if="anchor" class="about">
          <span class="pn-faint">About {{ anchor.page === null ? 'the passage' : `p. ${anchor.page}` }}</span>
          <q v-if="anchor.quote">{{ excerpt(anchor.quote) }}</q>
          <button type="button" class="drop" :aria-label="`Ask about the whole ${noun()} instead`" @click="detached = true">×</button>
        </p>
        <NoteEditor
          ref="editor"
          v-model="question"
          verb="Ask"
          label="Question"
          :placeholder="`Ask the ${noun()} a question`"
          :rows="3"
          :max="4000"
          :busy="asking"
          @submit="ask"
          @cancel="question = ''"
        />
      </div>
      <!-- The end of the content: the composer sticks over the thread, so following scrolls here. -->
      <span ref="tail" aria-hidden="true" />
    </template>
  </section>
</template>

<style scoped>
.ask {
  display: flex;
  flex-direction: column;
  min-height: 100%;
}

.state {
  margin: var(--pn-space-4) var(--pn-space-3);
}

.detail {
  display: block;
  margin-top: var(--pn-space-2);
  font: 400 var(--pn-text-xs) / 1.5 var(--pn-font-mono);
  overflow-wrap: anywhere;
}

.top {
  display: flex;
  gap: var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-3) 0;
}

.pick {
  flex: 1;
  min-width: 0;
}

.lede {
  margin: 0;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.thread {
  display: flex;
  flex-direction: column;
}

/* j and k scroll answers clear of the sticky tabs, and mark the one they moved to. */
.thread > [data-exchange] {
  scroll-margin-top: 48px;
}

.thread > .current {
  box-shadow: inset 2px 0 0 var(--pn-text);
}

.starts {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--pn-space-1);
  padding: var(--pn-space-3);
}

.start {
  min-height: 34px;
  padding: 6px var(--pn-space-3);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.35 var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.start:hover {
  border-color: var(--pn-border-strong);
  background: var(--pn-surface-muted);
}

.err {
  margin: var(--pn-space-2) var(--pn-space-3);
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.compose {
  position: sticky;
  bottom: 0;
  margin-top: auto;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

.about {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  margin: 0;
  font-size: var(--pn-text-sm);
}

.about q {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font: italic 400 var(--pn-text-sm) var(--pn-font-source);
}

.drop {
  margin-left: auto;
  width: 32px;
  height: 32px;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
  cursor: pointer;
}
</style>
