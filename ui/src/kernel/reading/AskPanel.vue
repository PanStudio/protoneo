<script setup lang="ts">
// Asking the source. One conversation at a time; it belongs to this source and,
// opened from a run, may also cite that run's record. Questions can hang on the
// passage in hand, which the reader then reads first. You steer in ink at the
// foot; each answer comes back in pencil, signed and checked.
import { computed, inject, nextTick, ref, watch } from 'vue'
import { useSourceNoun } from '../record/verify'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PIcon from '../ui/PIcon.vue'
import PProvenance from '../ui/PProvenance.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PSteer from '../ui/PSteer.vue'
import AskStarts from './AskStarts.vue'
import { sectionsFor, spentOn } from './clock'
import ExchangeView from './ExchangeView.vue'
import { ASK_LEADS, type AskLead } from './leads'
import { localityOf } from './locality'
import ReaderStopped from './ReaderStopped.vue'
import type { ReaderStore } from './reader'
import { RELIED_ON } from './relied'
import { probes, unasked, unreadLeads } from './roomLeads'
import type { Anchor, Passage } from './types'

const MAX = 4000

const props = defineProps<{
  store: ReaderStore
  passage: Passage | null
  spanInfo: (spanId: string) => { page: number | null; label: string } | null
}>()
const emit = defineEmits<{ span: [spanId: string, quote: string | null]; event: [eventId: string]; note: [passage: Passage] }>()
const question = defineModel<string>('question', { default: '' })
const noun = useSourceNoun()
const system = useSystemStore()

const tail = ref<HTMLElement | null>(null)
const thread = ref<HTMLElement | null>(null)
/** The answer j and k last moved to. */
const current = ref<string | null>(null)
const steer = ref<InstanceType<typeof PSteer> | null>(null)
const detached = ref(false)

const anchor = computed(() => (detached.value || !props.passage?.spanIds.length ? null : props.passage))
const asking = computed(() => !!props.store.live && !props.store.live.finished)
const exchanges = computed(() => props.store.current?.exchanges ?? [])
const over = computed(() => Math.max(0, question.value.trim().length - MAX))
const model = computed(() => props.store.info?.model ?? null)
const where = (m: string | null | undefined) => localityOf(m ?? model.value, system.lineup?.roles ?? [])
// Questions to start with: the desk's own from the review, the sections it leans on
// that the reader has not read, then what any paper is asked. None asked twice.
const deskLeads = inject(ASK_LEADS, null)
const relied = inject(RELIED_ON, null)
const asked = computed(() => new Set(exchanges.value.map((e) => e.question)))
const review = computed(() => {
  const id = props.store.sourceId
  return unasked([...(deskLeads?.value ?? []), ...unreadLeads(sectionsFor(id), spentOn(id), relied?.value)], asked.value)
})
const any = computed(() => unasked(probes(noun()), asked.value))
const askLead = (lead: AskLead) => void ask(lead.question, lead.about)

watch(() => props.passage, () => (detached.value = false))
watch(() => props.store.current?.conversation_id, () => (current.value = null))
watch(() => props.store.status, (s) => s === 'ready' && void system.loadSummary(), { immediate: true })

function excerpt(text: string): string {
  return text.length > 140 ? `${text.slice(0, 139)}…` : text
}

async function ask(text: string, about: Passage | null = anchor.value): Promise<void> {
  const said = text.trim()
  if (!said || said.length > MAX || asking.value) return
  question.value = ''
  void follow()
  await props.store.ask(said, about)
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

// The first `a` lands while the reader is still loading: focus the composer once it mounts.
let wantFocus = false
watch(steer, (s) => s && wantFocus && ((wantFocus = false), s.focus()))
function focus(): void {
  if (steer.value) steer.value.focus()
  else wantFocus = true
}

defineExpose({ focus, step })
</script>

<template>
  <section class="ask" :aria-label="`Ask the ${noun()}`">
    <PSkeleton v-if="store.status === 'loading' || store.status === 'idle'" class="state" :lines="3" />
    <PEmpty v-else-if="store.status === 'unavailable'" class="state" title="Asking is not available yet">This server does not answer questions yet.</PEmpty>
    <PEmpty v-else-if="store.status === 'error'" class="state" title="Could not reach the reader" tone="bad" :retry="() => store.load()">{{ store.error }}</PEmpty>
    <PEmpty v-else-if="!store.info?.available" class="state" title="No reader is set up" icon="chat">
      Asking needs a model in the reader seat of the lineup.
      <span v-if="store.info?.detail" class="detail pn-faint">{{ store.info.detail }}</span>
      <template #actions><PButton to="/settings/models">Open model settings</PButton></template>
    </PEmpty>

    <template v-else>
      <header v-if="store.conversations.length || store.current" class="top">
        <select class="pn-input pick" aria-label="Conversation" :value="store.current?.conversation_id ?? ''" :disabled="asking" @change="pick">
          <option value="">{{ store.current ? 'Start a new conversation' : `New conversation · ${store.conversations.length} earlier` }}</option>
          <option v-for="c in store.conversations" :key="c.conversation_id" :value="c.conversation_id">
            {{ c.title || 'Untitled' }} · {{ c.exchange_count }}
          </option>
        </select>
        <PButton v-if="store.current" size="sm" variant="ghost" icon="plus" :disabled="asking" @click="store.startOver()">New</PButton>
      </header>

      <!-- A long thread moves to a virtualized list once the kernel has one. -->
      <div ref="thread" class="thread">
        <ExchangeView
          v-for="e in exchanges"
          :key="e.exchange_id"
          :class="{ current: e.exchange_id === current }"
          :aria-current="e.exchange_id === current || undefined"
          :exchange="e"
          :span-info="spanInfo"
          :where="where(e.model)"
          notable
          @span="(id, quote) => emit('span', id, quote)"
          @event="emit('event', $event)"
          @again="again"
          @note="emit('note', $event)"
        />
        <ExchangeView v-if="store.live" :exchange="store.live.exchange" :live="store.live" :span-info="spanInfo" :model="model" :where="where(store.live.exchange?.model)" @stop="store.stop()" />
      </div>

      <div v-if="!exchanges.length && !store.live" class="starts">
        <div class="who">
          <p class="who-says">
            Answers come back in pencil from the {{ noun() }} alone<template v-if="store.runId"> and the run's record</template>, every quote checked. You decide what to keep.
          </p>
          <PProvenance who="Reader" :model="model" :where="where(null)" />
        </div>
        <ReaderStopped :where="where(null)" />
        <AskStarts :review="review" :any="any" :noun="noun()" @ask="askLead" />
      </div>

      <p v-if="store.askError" class="err" role="alert">{{ store.askError }}</p>

      <div class="compose">
        <AskStarts v-if="(exchanges.length || store.live) && (review.length || any.length)" compact :review="review" :any="any" :noun="noun()" @ask="askLead" />
        <PSteer
          ref="steer"
          v-model="question"
          label="Your question"
          placeholder="What do you want to know?"
          :rows="2"
          :busy="asking"
          send-label="Ask"
          @send="ask(question)"
          @stop="store.stop()"
        >
          <template #extra>
            <p v-if="anchor" class="about">
              <span class="where">About {{ anchor.page === null ? 'the passage' : `p. ${anchor.page}` }}</span>
              <q v-if="anchor.quote">{{ excerpt(anchor.quote) }}</q>
              <button type="button" class="drop" :aria-label="`Ask about the whole ${noun()} instead`" @click="detached = true"><PIcon name="close" :size="14" /></button>
            </p>
            <span v-else class="about whole">About the whole {{ noun() }}</span>
            <span v-if="over" class="over" role="status">{{ over }} characters over the limit</span>
          </template>
        </PSteer>
        <p v-if="exchanges.length || store.live" class="lede">
          The reader answers from the {{ noun() }} only, and every quote it gives is checked against it.<template v-if="store.runId"> This conversation may also cite the run's record.</template>
        </p>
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
  align-items: center;
  gap: var(--pn-space-1);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-2);
}

.pick {
  flex: 1;
  min-width: 0;
  border-color: var(--pn-border-control);
  font-weight: 500;
}

.thread {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding-inline: var(--pn-space-1);
}

/* j and k scroll answers clear of the sticky tabs, and mark the one they moved to. */
.thread > [data-exchange] {
  scroll-margin-top: 96px;
}

.thread > .current {
  box-shadow: inset 2px 0 0 var(--pn-ink);
}

.starts {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-4);
}

.who {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin-bottom: var(--pn-space-3);
  padding: var(--pn-space-1) var(--pn-space-1) var(--pn-space-4);
  border-bottom: 1px solid var(--pn-border);
}

.who-says {
  margin: 0;
  max-width: 40ch;
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  font-weight: 500;
  line-height: 1.4;
  text-wrap: pretty;
}

.err {
  margin: var(--pn-space-2) var(--pn-space-4);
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
  background: var(--pn-bg);
}

.lede {
  margin: 0;
  padding-inline: var(--pn-space-1);
  text-wrap: pretty;
  color: var(--pn-text-faint);
  font-size: 12px;
  line-height: 1.4;
}

/* The terms of asking show while you write a question; the rest of the time the
   answers keep the room, as each one carries its own provenance and checks. A
   phone, short of height and under its keyboard, keeps them for screen readers. */
.compose:not(:focus-within) .lede {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}

@media (max-width: 700px) {
  .compose .lede {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
    white-space: nowrap;
  }
}

/* What the question hangs on, at the foot of your words, left of the send. */
.about {
  flex: 1 1 160px;
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-width: 0;
  min-height: 28px;
  margin: 0 auto 0 0;
  padding: 0 2px 0 var(--pn-space-2);
  border-radius: var(--pn-radius);
  background: var(--pn-ink-ground);
  font-size: var(--pn-text-xs);
}

.about.whole {
  flex: 0 1 auto;
  padding-right: var(--pn-space-2);
  background: none;
  color: var(--pn-text-faint);
}

/* A touch screen has no keys to name. */
@media (pointer: coarse) {
  .ask :deep(.hint) {
    display: none;
  }
}

.over {
  flex-basis: 100%;
  color: var(--pn-danger);
  font-size: var(--pn-text-xs);
}

.where {
  flex: none;
  color: var(--pn-text-muted);
  font-weight: 500;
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
  display: grid;
  place-items: center;
  flex: none;
  width: 28px;
  height: 28px;
  margin-left: auto;
  border: 0;
  border-radius: var(--pn-radius-sm);
  background: none;
  color: var(--pn-text-muted);
  cursor: pointer;
}

.drop:hover {
  background: var(--pn-surface);
  color: var(--pn-text);
}
</style>
