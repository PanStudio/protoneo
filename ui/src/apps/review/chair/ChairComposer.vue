<script setup lang="ts">
// The chair's word on a passage or a claim: you steering the panel. What it is
// and who it goes to sit above your words, which you write in the steering
// field, on your ground with an ink rule. While the run is live it records an
// intervention and shows the kernel's check of the quote. After the run only a
// question works, through the interview, because a finished run does not
// reopen; the panelist's reply comes back as an exchange, in pencil.
// No layout assumptions: the embedding page decides the width.
import { computed, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import PCite from '../../../kernel/record/PCite.vue'
import SeatText from '../../../kernel/record/SeatText.vue'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import type { InterviewAnswer, LedgerEntry, PassageCitation } from '../../../kernel/run/adapters'
import { modelWhere, roster } from '../../../kernel/run/display'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PExchange from '../../../kernel/ui/PExchange.vue'
import PSteer from '../../../kernel/ui/PSteer.vue'
import { askableSeats, chairSeat, clipQuote, MAX_QUOTE, panelSeats } from './model'

type Kind = 'question' | 'challenge' | 'note' | 'answer'

const props = defineProps<{
  run: RunStore
  passage: { spanIds: string[]; quote: string | null; page: number | null } | null
  target: LedgerEntry | null
  kind?: Kind
  /** A thread beside this composer shows accepted answers, so they are not repeated here. */
  threaded?: boolean
}>()
const emit = defineEmits<{ sent: [event: LedgerEntry]; cancel: [] }>()

const KINDS: { id: Exclude<Kind, 'answer'>; live: string; after: string }[] = [
  { id: 'question', live: 'Question', after: 'Ask' },
  { id: 'challenge', live: 'Challenge', after: 'Challenge' },
  { id: 'note', live: 'Note', after: 'Note' },
]
const NAME_BY_KIND = `kind-${Math.random().toString(36).slice(2)}`

const people = computed(() => roster(props.run.participants))
const chair = computed(() => chairSeat(props.run.participants))
const seats = computed(() => panelSeats(props.run.participants))
const askable = computed(() => askableSeats(props.run.participants))
const finished = computed(() => props.run.isTerminal)
const noSeat = computed(() => !finished.value && !chair.value)
const atGate = computed(() => props.run.awaitingHuman.some((t) => t.phase === 'gate'))

const choice = ref<Kind>('question')
const text = ref('')
const whole = ref(true)
const chosen = ref<string[]>([])
const panelist = ref('')
const sending = ref(false)
const failure = shallowRef<{ message: string; details: string[] } | null>(null)
const recorded = shallowRef<LedgerEntry | null>(null)
const recordedTiming = ref('')
const answer = shallowRef<InterviewAnswer | null>(null)
// The answer's words as the seat writes them; the quote check comes with `answer`.
const draft = shallowRef<{ participantId: string; text: string } | null>(null)

// A challenge goes to whoever made the claim; anything else defaults to the whole panel.
function resetAddressees(): void {
  const speaker = props.target?.speaker
  const own = choice.value === 'challenge' && !!speaker && seats.value.some((s) => s.participantId === speaker)
  whole.value = !own
  chosen.value = own ? [speaker] : []
}

watch(
  () => [props.kind, props.target?.eventId] as const,
  ([k, target]) => {
    choice.value = finished.value ? 'question' : (k ?? (target ? 'challenge' : 'question'))
    resetAddressees()
  },
  { immediate: true },
)
watch(finished, (done) => done && (choice.value = 'question'))
watch(choice, resetAddressees)
watch(
  askable,
  (list) => {
    if (!panelist.value) panelist.value = list[0]?.participantId ?? ''
  },
  { immediate: true },
)

const answering = computed(() => choice.value === 'answer' && !finished.value)
const clip = computed(() => (props.passage?.quote ? clipQuote(props.passage.quote) : null))
const citations = computed<PassageCitation[]>(() => {
  const spanId = props.passage?.spanIds[0]
  return spanId && clip.value?.text ? [{ spanId, quote: clip.value.text }] : []
})
const addressees = computed(() => (whole.value ? seats.value.map((s) => s.participantId) : chosen.value))
const missing = computed(() => {
  if (finished.value) return askable.value.length ? null : 'This run has no panelist to ask.'
  if (choice.value === 'challenge' && !props.target) return 'A challenge disputes one claim. Choose a claim first, then challenge it.'
  if (choice.value === 'answer' && !props.target) return 'Choose the question this answers.'
  if (choice.value === 'question' && !addressees.value.length) return 'Choose who should answer.'
  return null
})
const canSend = computed(() => !sending.value && !missing.value && text.value.trim().length > 0)
const sendLabel = computed(() => (finished.value ? 'Ask' : { question: 'Send question', challenge: 'Send challenge', note: 'Send note', answer: 'Send answer' }[choice.value]))
const steerLabel = computed(() => (finished.value ? 'Your question to a panelist' : { question: 'Your question for the panel', challenge: 'Your challenge', note: 'Your note', answer: 'Your answer' }[choice.value]))
const tried = ref(false)
const placeholder = computed(() => (finished.value ? 'What you want to ask' : { question: 'What you want to ask', challenge: 'Why this claim does not hold', note: 'What the panel should read', answer: 'Your answer' }[choice.value]))

function preview(s: string, n = 180): string {
  return s.length > n ? `${s.slice(0, n - 1)}…` : s
}

function describe(cause: unknown): { message: string; details: string[] } {
  if (!(cause instanceof ApiError)) throw cause
  const errors = Array.isArray(cause.problem.errors) ? cause.problem.errors.map(String) : []
  return { message: cause.detail ?? `The server refused this (${cause.status}).`, details: errors }
}

function setAddressee(id: string, on: boolean): void {
  chosen.value = on ? [...chosen.value, id] : chosen.value.filter((x) => x !== id)
}

async function ask(): Promise<void> {
  const participantId = panelist.value
  draft.value = { participantId, text: '' }
  const result = await props.run
    .interview({ participantId, question: text.value.trim(), about: props.target?.eventId, passages: citations.value }, (words) => {
      draft.value = { participantId, text: words }
    })
    .finally(() => (draft.value = null))
  answer.value = result
  text.value = ''
  await props.run.refreshLedger()
  const question = props.run.ledger.find((e) => e.eventId === result.questionEventId)
  if (question) emit('sent', question)
}

async function intervene(): Promise<void> {
  const event = await props.run.intervene({
    text: text.value.trim(),
    kind: choice.value as 'question' | 'challenge' | 'note' | 'answer',
    targets: props.target ? [props.target.eventId] : [],
    addressedTo: answering.value ? [] : addressees.value,
    participantId: chair.value!.participantId,
    citations: citations.value,
  })
  recordedTiming.value = atGate.value ? 'It goes to the panel when you send your agenda.' : 'The panel sees it on its next step.'
  recorded.value = event
  text.value = ''
  emit('sent', event)
}

async function submit(): Promise<void> {
  tried.value = true
  if (!canSend.value) return
  sending.value = true
  failure.value = null
  recorded.value = null
  answer.value = null
  try {
    await (finished.value ? ask() : intervene())
    tried.value = false
  } catch (cause) {
    failure.value = describe(cause)
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <form class="composer" @submit.prevent="submit">
    <p v-if="noSeat" class="plain">This run has no chair, so it takes nothing from you while it runs. You can ask a panelist once it finishes.</p>

    <template v-else>
      <figure v-if="passage" class="passage pn-own--source">
        <blockquote v-if="clip">“{{ clip.text }}”</blockquote>
        <figcaption>
          <span v-if="passage.page !== null">Page {{ passage.page }}</span>
          <span v-if="clip?.clipped">Clipped to {{ MAX_QUOTE }} characters, the longest quote the check takes.</span>
          <span v-if="!clip">No exact words are selected, so this goes without a quote.</span>
        </figcaption>
      </figure>

      <div v-if="target && !answering" class="target pn-pencil">
        <span class="pn-label">{{ choice === 'challenge' ? 'Challenging' : 'About' }}</span>
        <p><b class="pn-who" :style="{ '--who': people.color(target.speaker) }">{{ people.short(target.speaker) }}</b> {{ preview(target.text) }}</p>
      </div>

      <template v-if="!answering">
        <div class="pn-seg" role="radiogroup" aria-label="What this is">
          <label v-for="k in KINDS" :key="k.id" :class="{ on: choice === k.id, off: finished && k.id !== 'question' }">
            <input v-model="choice" type="radio" :name="NAME_BY_KIND" :value="k.id" :disabled="sending || (finished && k.id !== 'question')" />
            {{ finished ? k.after : k.live }}
          </label>
        </div>
        <p v-if="finished" class="hint">The run has finished, so challenges and notes are closed. You can still ask one panelist about the record.</p>

        <label v-if="finished" class="who">
          <span>Ask</span>
          <select v-model="panelist" class="pn-input" :disabled="sending">
            <option v-for="p in askable" :key="p.participantId" :value="p.participantId">{{ p.role }}</option>
          </select>
        </label>
        <fieldset v-else class="to" :disabled="sending">
          <legend>To</legend>
          <label class="pn-check"><input v-model="whole" type="checkbox" /><span>Whole panel</span></label>
          <label v-for="s in seats" :key="s.participantId" class="pn-check">
            <input type="checkbox" :checked="whole || chosen.includes(s.participantId)" :disabled="whole" @change="setAddressee(s.participantId, ($event.target as HTMLInputElement).checked)" />
            <span class="pn-who" :style="{ '--who': people.color(s.participantId) }">{{ people.short(s.participantId) }}</span>
          </label>
        </fieldset>
      </template>

      <PSteer v-model="text" :label="steerLabel" :placeholder="placeholder" :disabled="sending" :send-label="sendLabel" :rows="3" @send="submit">
        <template #extra>
          <PButton size="sm" variant="ghost" @click="emit('cancel')">Close</PButton>
        </template>
      </PSteer>
      <p v-if="missing" class="hint" :role="tried ? 'alert' : undefined">{{ missing }}</p>
    </template>

    <div v-if="failure" class="bad" role="alert">
      <p>{{ failure.message }}</p>
      <ul v-if="failure.details.length"><li v-for="(d, i) in failure.details" :key="i">{{ d }}</li></ul>
    </div>

    <p v-if="recorded" class="verdict" role="status">
      <span class="pn-sign pn-sign--ink" aria-hidden="true" />
      <b>Yours, in the record.</b>
      <VerifyMark :status="recorded.verification" />
      <span v-if="recorded.verification === 'unverified' || recorded.verification === 'partially_verified'">The quote did not match the source, so your item stays flagged.</span>
      <span>{{ recordedTiming }}</span>
    </p>

    <PExchange
      v-if="draft"
      kind="Answer"
      :who="people.label(draft.participantId)"
      state="streaming"
      :phase="draft.text ? 'Writing. Quotes are checked when it finishes' : 'Reading the record'"
      aria-busy="true"
    >
      <p v-if="draft.text" class="pn-read"><SeatText :text="draft.text" :speaker="draft.participantId" /></p>
    </PExchange>

    <PExchange
      v-if="answer && !(threaded && answer.status === 'accepted')"
      kind="Answer"
      :who="people.label(answer.participantId)"
      :model="answer.modelServed"
      :where="modelWhere(answer.modelServed)"
      :state="answer.status !== 'accepted' ? 'error' : 'idle'"
      :error="answer.status !== 'accepted' ? (answer.error ?? (answer.violations.join('; ') || 'The panelist could not answer.')) : null"
      :statuses="answer.citations.length ? answer.citations.map((c) => c.status) : null"
      :lines="10"
      aria-live="polite"
    >
      <p v-if="answer.text" class="pn-read"><SeatText :text="answer.text" :speaker="answer.participantId" /></p>
      <template v-if="answer.citations.length" #quotes>
        <ul class="cites">
          <li v-for="(c, i) in answer.citations" :key="i"><PCite :quote="c.quote" :status="c.status" /></li>
        </ul>
      </template>
    </PExchange>

    <div v-if="noSeat" class="actions">
      <PButton variant="ghost" @click="emit('cancel')">Close</PButton>
    </div>
  </form>
</template>

<style scoped>
.composer {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  font-size: var(--pn-text-sm);
}

.plain {
  color: var(--pn-text-muted);
}

.passage {
  margin: 0;
}

/* The passage in hand is the paper's words: roman serif behind the paper's rule. */
blockquote {
  margin: 0;
  font: 400 var(--pn-text-md) / 1.5 var(--pn-font-source);
  max-height: 11em;
  overflow-y: auto;
}

figcaption {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 10px;
  margin-top: 4px;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.target {
  padding-block: 8px;
  padding-right: 12px;
}

.target p {
  margin-top: 2px;
  overflow-wrap: anywhere;
}

.hint {
  color: var(--pn-text-muted);
}

.who {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-weight: 550;
}

.to {
  display: flex;
  flex-wrap: wrap;
  gap: 0 16px;
  margin: 0;
  padding: 0;
  border: 0;
  min-width: 0;
}

.to legend {
  padding: 0;
  font-weight: 550;
}

.to label {
  align-items: center;
  min-height: var(--pn-control-height);
}

.to input {
  margin: 0;
}

.bad {
  padding: 8px 12px;
  border-radius: var(--pn-radius);
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
  overflow-wrap: anywhere;
}

.bad ul {
  margin: 4px 0 0;
  padding-left: 1.2em;
}

.verdict {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
  color: var(--pn-text-muted);
}

.verdict b {
  color: var(--pn-ink);
}

.pn-read {
  font-size: var(--pn-text-md);
  line-height: 1.5;
  white-space: pre-line;
  overflow-wrap: anywhere;
}

.cites {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
