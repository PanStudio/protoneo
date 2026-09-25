<script setup lang="ts">
// Ask one participant a question about the record, optionally about a crux
// event. Answers carry citations with their kernel verification status.
import './run.css'
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { useRunStore } from '../stores/run'
import type { CitationSelection, InterviewAnswer } from './adapters'
import { roster as makeRoster, verificationLabel, verificationTone } from './display'

const props = defineProps<{ runId: string }>()
const emit = defineEmits<{ citation: [selection: CitationSelection] }>()

const store = useRunStore(props.runId)
if (store.status === 'idle') void store.load()

const people = computed(() => makeRoster(store.participants))
const panelists = computed(() => store.participants.filter((p) => p.kind !== 'human'))
const topics = computed(() =>
  (store.snapshot?.cruxes ?? [])
    .map((c) => c.eventId ?? (c.criterionId ? store.ledger.find((e) => e.kind === 'decision' && e.criterionId === c.criterionId)?.eventId : null))
    .filter((id): id is string => !!id)
    .map((id) => {
      const e = store.ledger.find((x) => x.eventId === id)
      return { id, label: e ? `${id}: ${e.text.slice(0, 80)}` : id }
    }),
)

const participantId = ref('')
const about = ref('')
const question = ref('')
const asking = ref(false)
const failure = ref<string | null>(null)
const answers = shallowRef<InterviewAnswer[]>([])

async function ask(): Promise<void> {
  if (!participantId.value || !question.value.trim()) return
  asking.value = true
  failure.value = null
  try {
    const answer = await store.interview({
      participantId: participantId.value,
      question: question.value.trim(),
      about: about.value || undefined,
    })
    answers.value = [answer, ...answers.value]
    question.value = ''
  } catch (cause) {
    failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    asking.value = false
  }
}
</script>

<template>
  <section class="pn-panel" aria-labelledby="interview-heading">
    <h2 id="interview-heading">Ask the panel</h2>
    <form class="ask" @submit.prevent="ask">
      <div class="row">
        <select v-model="participantId" class="pn-input" aria-label="Panelist" required>
          <option value="" disabled>Choose a panelist</option>
          <option v-for="p in panelists" :key="p.participantId" :value="p.participantId">{{ p.role }}</option>
        </select>
        <select v-model="about" class="pn-input" aria-label="About">
          <option value="">About the whole record</option>
          <option v-for="t in topics" :key="t.id" :value="t.id">{{ t.label }}</option>
        </select>
      </div>
      <textarea v-model="question" class="pn-input" rows="3" placeholder="Your question" aria-label="Question" :disabled="asking" />
      <div>
        <button type="submit" class="pn-btn" data-variant="primary" :disabled="asking || !participantId || !question.trim()">
          {{ asking ? 'Waiting for the answer' : 'Ask' }}
        </button>
      </div>
      <p v-if="failure" class="pn-error" role="alert">{{ failure }}</p>
    </form>

    <article v-for="a in answers" :key="a.turnId || a.question" class="answer">
      <header class="head">
        <span class="pn-dot" :style="{ background: people.color(a.participantId) }" />
        <strong>{{ people.label(a.participantId) }}</strong>
        <span v-if="a.verification && verificationLabel(a.verification)" class="pn-badge" :data-tone="verificationTone(a.verification)">
          {{ verificationLabel(a.verification) }}
        </span>
        <span v-if="a.status !== 'accepted'" class="pn-badge" data-tone="danger">{{ a.status }}</span>
      </header>
      <p class="q">{{ a.question }}</p>
      <p v-if="a.text" class="text">{{ a.text }}</p>
      <p v-if="a.error" class="pn-error">{{ a.error }}</p>
      <ul v-if="a.citations.length > 0" class="cites">
        <li v-for="(c, i) in a.citations" :key="i">
          <button
            type="button"
            class="pn-cite"
            :data-tone="c.status === 'verified' ? 'ok' : c.status === 'not_checked' ? '' : 'danger'"
            @click="emit('citation', { eventId: a.turnId, citation: c })"
          >
            "{{ c.quote || c.spanId }}"<span v-if="c.status !== 'verified'"> ({{ c.status.replace(/_/g, ' ') }})</span>
          </button>
        </li>
      </ul>
    </article>
  </section>
</template>

<style scoped>
.ask {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}

.row select {
  flex: 1 1 160px;
}

textarea {
  resize: vertical;
}

.answer {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding-top: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
}

.head {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
}

.q {
  margin: 0;
  color: var(--pn-text-muted);
  font-style: italic;
}

.text {
  margin: 0;
  white-space: pre-wrap;
}

.cites {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
</style>
