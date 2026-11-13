<script setup lang="ts">
// Ask any panelist, or the synthesizer, about the record, as of the end of
// any phase. Earlier questions and answers come from the ledger, so the
// thread persists. Answers carry quotes with their verification (rule 6).
import { computed, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../api/problem'
import PCite from '../record/PCite.vue'
import RecordProse from '../record/RecordProse.vue'
import { useRunStore } from '../stores/run'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import POwn from '../ui/POwn.vue'
import type { CitationSelection, InterviewAnswer, LedgerCitation } from './adapters'
import { roster as makeRoster } from './display'
import { phaseRanges } from './speaking'

const props = withDefaults(
  defineProps<{
    runId: string
    /** Off shows only what was asked before, for a page that brings its own composer. */
    compose?: boolean
  }>(),
  { compose: true },
)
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
// The answer being written: its words arrive before the quote check runs.
const live = shallowRef<{ participantId: string; question: string; text: string } | null>(null)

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
  const asked = { participantId: participantId.value, question: question.value.trim(), text: '' }
  live.value = asked
  try {
    const answer = await store.interview({ participantId: asked.participantId, question: asked.question, asOf: asOf.value ?? undefined }, (text) => {
      live.value = { ...asked, text }
    })
    fresh.value = [...fresh.value, fromAnswer(answer, label)]
    question.value = ''
  } catch (cause) {
    failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    asking.value = false
    live.value = null
  }
}
</script>

<template>
  <div :class="['ask', { bare: !compose }]">
    <aside v-if="compose" class="who" aria-label="Seats">
      <span class="pn-label">Ask a seat</span>
      <label v-for="p in panelists" :key="p.participantId" :class="['p', { on: participantId === p.participantId }]">
        <input v-model="participantId" type="radio" name="panelist" :value="p.participantId" class="pn-sr-only" />
        <span class="sw" :style="{ background: people.color(p.participantId) }" aria-hidden="true" />
        <span class="col">
          <b>{{ p.role }}</b>
          <span class="pn-faint pn-mono m">{{ p.model?.split('/').slice(1).join('/') || p.model }}</span>
        </span>
      </label>
    </aside>

    <section v-if="compose || thread.length" class="thread" aria-live="polite">
      <span v-if="!compose && thread.length" class="pn-label">Asked so far</span>
      <PEmpty v-if="compose && !thread.length" title="No questions asked yet">
        Ask a seat why an issue matters, what would change its position, or how it read a passage. Answers quote the source and undergo the quote check.
      </PEmpty>
      <article v-for="x in thread" :key="x.key" class="x">
        <POwn by="you" label="Yours" :meta="x.asOf ? `as of the end of ${x.asOf}` : undefined">
          <p class="pn-prose">{{ x.question }}</p>
        </POwn>
        <POwn by="panel" :label="people.label(x.participantId)">
          <p v-if="x.failed" class="err">{{ x.failed }}</p>
          <RecordProse v-if="x.text" :text="x.text" :speaker="x.participantId" />
          <ul v-if="x.citations.length" class="cites">
            <li v-for="(c, i) in x.citations" :key="i">
              <PCite
                :quote="c.quote || c.spanId || ''"
                :status="c.status"
                :span="c.spanId ? `s:${c.spanId.split(':').pop()}` : null"
                :citation="c"
                @open="emit('citation', { eventId: c.eventId ?? '', citation: c })"
              />
            </li>
          </ul>
        </POwn>
      </article>

      <article v-if="live" class="x" aria-busy="true">
        <POwn by="you" label="Yours"><p class="pn-prose">{{ live.question }}</p></POwn>
        <POwn by="panel" :label="people.label(live.participantId)">
          <p class="pn-prose pn-caret draft">{{ live.text }}</p>
          <p class="pn-faint note">{{ live.text ? 'Writing. Quotes are checked when it finishes.' : 'Reading the record.' }}</p>
        </POwn>
      </article>

      <POwn v-if="compose" by="you" label="Yours · question" class="compose-wrap">
        <form class="compose" @submit.prevent="ask">
          <textarea
            v-model="question"
            class="pn-input"
            rows="3"
            :placeholder="participantId ? `Ask ${people.label(participantId)}` : 'Choose a seat on the left first'"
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
            <PButton type="submit" variant="primary" icon="chat" :loading="asking" :disabled="!participantId || !question.trim()">
              Ask question
            </PButton>
          </div>
          <p v-if="failure" class="err" role="alert">{{ failure }}</p>
          <p class="pn-faint note">Each question runs one model turn and appends the answer to the record.</p>
        </form>
      </POwn>
    </section>
  </div>
</template>

<style scoped>
.ask {
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr);
  gap: var(--pn-space-6);
  align-items: start;
}

.ask.bare {
  grid-template-columns: minmax(0, 1fr);
}

/* Beside a paper the thread is column text, not a page of prose. */
.ask.bare .thread :deep(.pn-prose) {
  font-size: var(--pn-text-md);
  line-height: 1.55;
}

.who {
  display: flex;
  flex-direction: column;
  gap: 4px;
  position: sticky;
  top: calc(var(--pn-above, 0px) + 12px);
}

.p {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: var(--pn-radius);
  cursor: pointer;
  font-size: var(--pn-text-sm);
}

.p:hover {
  background: var(--pn-surface-muted);
}

/* The seat in hand is lifted, like the current place in the nav. */
.p.on {
  border-color: var(--pn-border);
  background: var(--pn-surface-raised);
  box-shadow: var(--pn-shadow-sheet);
}

.p:focus-within {
  outline: 2px solid var(--pn-accent);
}

.sw {
  width: 8px;
  height: 8px;
  margin-top: 5px;
  border-radius: 50%;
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
  gap: var(--pn-space-5);
  max-width: 820px;
}

.x {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.cites {
  list-style: none;
  margin: var(--pn-space-2) 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.compose-wrap {
  padding-top: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
}

.compose {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.bar {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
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

.draft {
  white-space: pre-line;
  overflow-wrap: anywhere;
}

@media (max-width: 800px) {
  .ask {
    grid-template-columns: minmax(0, 1fr);
  }

  .who {
    position: static;
  }

  .when {
    width: 100%;
  }
}
</style>
