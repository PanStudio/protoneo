<script setup lang="ts">
// Ask any panelist, or the synthesizer, about the record, as of the end of
// any phase. Earlier questions and answers come from the ledger, so the
// thread persists. Answers carry quotes with their verification (rule 6).
import { computed, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../api/problem'
import RecordProse from '../record/RecordProse.vue'
import VerifyMark from '../record/VerifyMark.vue'
import { useRunStore } from '../stores/run'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import type { CitationSelection, InterviewAnswer, LedgerCitation } from './adapters'
import { roster as makeRoster } from './display'
import { phaseRanges } from './speaking'

const props = defineProps<{ runId: string }>()
const emit = defineEmits<{ citation: [selection: CitationSelection] }>()

const store = useRunStore(props.runId)
if (store.status === 'idle') void store.load()

interface Exchange {
  key: string
  participantId: string
  question: string
  text: string
  citations: LedgerCitation[]
  failed: string | null
  asOf: string | null
}

const people = computed(() => makeRoster(store.participants))
const panelists = computed(() => store.participants.filter((p) => p.kind !== 'human'))
const eventsByTurn = computed(() => {
  const m: Record<string, typeof store.ledger> = {}
  for (const e of store.ledger) if (e.turnId) (m[e.turnId] ??= []).push(e)
  return m
})
const maxSeq = computed(() => store.ledger[store.ledger.length - 1]?.seq ?? 0)
const phases = computed(() => phaseRanges(store.steps, eventsByTurn.value, maxSeq.value).filter((p) => p.to < maxSeq.value))

const participantId = ref('')
// The synthesizer answers for the whole panel, so it is the default.
watch(panelists, (list) => {
  if (!participantId.value) participantId.value = list.find((p) => /synth/i.test(p.role))?.participantId ?? list[0]?.participantId ?? ''
}, { immediate: true })
const asOf = ref<number | null>(null)
const question = ref('')
const asking = ref(false)
const failure = ref<string | null>(null)
const fresh = shallowRef<Exchange[]>([])

// Questions asked through this panel are ledger events by a probe speaker;
// their answers target them.
const history = computed<Exchange[]>(() =>
  store.ledger
    .filter((e) => e.speaker.startsWith('probe:') && e.kind === 'question')
    .map((q) => {
      const a = store.ledger.find((e) => e.kind === 'answer' && e.targets.includes(q.eventId))
      return {
        key: q.eventId,
        participantId: a?.speaker ?? q.addressedTo[0] ?? '',
        question: q.text,
        text: a?.text ?? '',
        citations: a?.citations ?? [],
        failed: a ? null : 'No answer recorded.',
        asOf: null,
      }
    }),
)
const thread = computed(() => {
  const seen = new Set(history.value.map((h) => h.question))
  return [...history.value, ...fresh.value.filter((f) => !seen.has(f.question))]
})

function fromAnswer(a: InterviewAnswer, label: string | null): Exchange {
  return {
    key: a.turnId || a.question,
    participantId: a.participantId,
    question: a.question,
    text: a.text,
    citations: a.citations,
    failed: a.status === 'accepted' ? null : (a.error ?? a.violations.join('; ') ?? a.status),
    asOf: label,
  }
}

async function ask(): Promise<void> {
  if (!participantId.value || !question.value.trim()) return
  asking.value = true
  failure.value = null
  const label = asOf.value === null ? null : (phases.value.find((p) => p.to === asOf.value)?.label ?? null)
  try {
    const answer = await store.interview({ participantId: participantId.value, question: question.value.trim(), asOf: asOf.value ?? undefined })
    fresh.value = [...fresh.value, fromAnswer(answer, label)]
    question.value = ''
  } catch (cause) {
    failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    asking.value = false
  }
}
</script>

<template>
  <div class="ask">
    <aside class="who" aria-label="Panelists">
      <span class="pn-label">Ask</span>
      <label v-for="p in panelists" :key="p.participantId" :class="['p', { on: participantId === p.participantId }]">
        <input v-model="participantId" type="radio" name="panelist" :value="p.participantId" class="pn-sr-only" />
        <span class="sw" :style="{ background: people.color(p.participantId) }" />
        <span class="col">
          <b>{{ p.role }}</b>
          <span class="pn-faint pn-mono m">{{ p.model?.split('/').slice(1).join('/') || p.model }}</span>
        </span>
      </label>
    </aside>

    <section class="thread" aria-live="polite">
      <PEmpty v-if="!thread.length" title="No questions yet" icon="chat">
        Ask a panelist why a weakness matters, what would change their score, or what they made of a passage. Answers quote the source and are checked like every other claim.
      </PEmpty>
      <article v-for="x in thread" :key="x.key" class="x">
        <p class="q"><span class="pn-label">You</span>{{ x.question }}<span v-if="x.asOf" class="pn-faint asof"> · as of the end of {{ x.asOf }}</span></p>
        <div class="a">
          <span class="pn-label" :style="{ color: people.color(x.participantId) }">{{ people.label(x.participantId) }}</span>
          <p v-if="x.failed" class="err">{{ x.failed }}</p>
          <RecordProse v-if="x.text" :text="x.text" />
          <ul v-if="x.citations.length" class="cites">
            <li v-for="(c, i) in x.citations" :key="i">
              <button type="button" class="quote" :disabled="!c.spanId" @click="emit('citation', { eventId: c.eventId ?? '', citation: c })">“{{ c.quote || c.spanId }}”</button>
              <VerifyMark :status="c.status" />
            </li>
          </ul>
        </div>
      </article>

      <form class="compose" @submit.prevent="ask">
        <textarea
          v-model="question"
          class="pn-input"
          rows="3"
          :placeholder="participantId ? `Ask the ${people.label(participantId)}` : 'Choose a panelist on the left first'"
          aria-label="Question"
          :disabled="asking || !participantId"
          @keydown.meta.enter="ask"
          @keydown.ctrl.enter="ask"
        />
        <div class="bar">
          <select v-model="asOf" class="pn-input when" aria-label="As of">
            <option :value="null">As of the full record</option>
            <option v-for="p in phases" :key="p.to" :value="p.to">As of the end of {{ p.label }}</option>
          </select>
          <span class="grow" />
          <PButton type="submit" variant="primary" icon="chat" :loading="asking" :disabled="!participantId || !question.trim()">Ask</PButton>
        </div>
        <p v-if="failure" class="err" role="alert">{{ failure }}</p>
        <p class="pn-faint note">Each question runs one model turn on the fleet. The answer joins the record.</p>
      </form>
    </section>
  </div>
</template>

<style scoped>
.ask {
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr);
  gap: 28px;
  align-items: start;
}

.who {
  display: flex;
  flex-direction: column;
  gap: 4px;
  position: sticky;
  top: 12px;
}

.p {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 8px 10px;
  border: 1px solid transparent;
  cursor: pointer;
  font-size: var(--pn-text-sm);
}

.p:hover {
  background: var(--pn-surface-muted);
}

.p.on {
  border-color: var(--pn-text);
  background: var(--pn-surface);
}

.p:focus-within {
  outline: 2px solid var(--pn-accent);
}

.sw {
  width: 8px;
  height: 8px;
  margin-top: 5px;
  flex: none;
}

.col {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.m {
  font-size: var(--pn-text-xs);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thread {
  display: flex;
  flex-direction: column;
  gap: 22px;
  max-width: 820px;
}

.x {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.q {
  display: flex;
  gap: 10px;
  align-items: baseline;
  font-weight: 500;
}

.asof {
  font-weight: 400;
  font-size: var(--pn-text-sm);
}

.a {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-left: 14px;
  border-left: 2px solid var(--pn-border);
}

.cites {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.cites li {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.quote {
  flex: 1;
  border: 0;
  background: none;
  padding: 0;
  text-align: left;
  color: var(--pn-text-muted);
  font: italic 400 var(--pn-read-size)/1.5 var(--pn-font-read);
  cursor: pointer;
}

.quote:hover:not(:disabled) {
  color: var(--pn-accent);
}

.compose {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 14px;
  border-top: 1px solid var(--pn-border);
}

.bar {
  display: flex;
  gap: 8px;
  align-items: center;
}

.when {
  width: auto;
}

.grow {
  flex: 1;
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.note {
  font-size: var(--pn-text-xs);
}

@media (max-width: 800px) {
  .ask {
    grid-template-columns: minmax(0, 1fr);
  }

  .who {
    position: static;
  }
}
</style>
