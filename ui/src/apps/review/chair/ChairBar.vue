<script setup lang="ts">
// The chair's place in a review, under the tabs on every tab while the panel
// works: who is working (pencil, a status), the way to an open agenda (ink,
// yours), and what panelists have asked, each an exchange you answer. Read
// back from REST and the replayed stream, so a reload lands on the same gate.
import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import { modelWhere, roster } from '../../../kernel/run/display'
import { speakingNow } from '../../../kernel/run/speaking'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PExchange from '../../../kernel/ui/PExchange.vue'
import PWorking from '../../../kernel/ui/PWorking.vue'
import PCite from '../../../kernel/record/PCite.vue'
import ChairComposer from './ChairComposer.vue'
import { chairSeat, questionsForChair } from './model'

const props = defineProps<{ run: RunStore }>()

// The socket normally keeps this fresh. Without it, REST still has to surface a new gate.
const POLL_MS = 5000

const listOpen = ref(false)
const answering = ref<string | null>(null)
const lastAnswer = shallowRef<{ event: LedgerEntry; atGate: boolean } | null>(null)

const chair = computed(() => chairSeat(props.run.participants))
const people = computed(() => roster(props.run.participants))
const gate = computed(() => props.run.awaitingHuman.find((t) => t.phase === 'gate' && t.participantId === chair.value?.participantId) ?? null)
const questions = computed(() => (chair.value ? questionsForChair(props.run.snapshot, props.run.ledger, chair.value.participantId) : []))
const speaking = computed(() => speakingNow(props.run.steps, props.run.ledger))
const live = computed(() => !!chair.value && !props.run.isTerminal)

// Panelists assess side by side, so the latest step can have several turns running.
const working = computed(() => {
  for (let i = props.run.steps.length - 1; i >= 0; i--) {
    const ids = props.run.steps[i]!.turns.filter((t) => t.status === 'running' && t.participantId !== chair.value?.participantId).map((t) => t.participantId)
    if (ids.length) return ids
  }
  return []
})
const workLine = computed(() => {
  if (props.run.runStatus === 'paused') return 'The run is paused.'
  const names = working.value.map((id) => people.value.short(id))
  if (names.length > 1) return `${names.slice(0, -1).join(', ')} and ${names.at(-1)} are working.`
  const now = speaking.value
  return now && now.participantId !== chair.value?.participantId ? `${people.value.label(now.participantId)} is speaking.` : 'The panel is working.'
})

const modelOf = (q: LedgerEntry) => (q.turnId ? (props.run.feed.turns[q.turnId]?.modelServed ?? null) : null)

function onAnswered(event: LedgerEntry): void {
  lastAnswer.value = { event, atGate: !!gate.value }
  answering.value = null
}

const timer = setInterval(() => {
  if (!live.value || props.run.connection === 'open') return
  void props.run.refreshTurns()
  void props.run.refreshLedger()
}, POLL_MS)
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <section v-if="live" class="bar" :class="{ held: gate }" aria-label="Chair">
    <div class="top">
      <RouterLink v-if="gate" class="ready" :to="{ query: { ...$route.query, tab: 'agenda', span: undefined } }" replace>
        <span class="pn-sign pn-sign--ink" aria-hidden="true" />
        Your agenda is ready
        <PIcon name="right" :size="14" />
      </RouterLink>
      <PWorking v-else class="work" inline :label="workLine" :state="run.runStatus === 'paused' ? 'queued' : 'working'" />
      <button v-if="questions.length" type="button" class="toggle" :aria-expanded="listOpen" @click="listOpen = !listOpen">
        <PIcon :name="listOpen ? 'down' : 'right'" :size="14" />
        {{ questions.length === 1 ? '1 panelist question is waiting for you' : `${questions.length} panelist questions are waiting for you` }}
      </button>
    </div>

    <ul v-if="listOpen && questions.length" class="questions">
      <li v-for="q in questions" :key="q.eventId">
        <PExchange
          kind="Question"
          :who="people.label(q.speaker)"
          :model="modelOf(q)"
          :where="modelWhere(modelOf(q))"
          :statuses="q.citations.length ? q.citations.map((c) => c.status) : null"
          :lines="4"
          dense
        >
          <p class="q">{{ q.text }}</p>
          <template v-if="q.citations.length" #quotes>
            <PCite v-for="(c, i) in q.citations" :key="i" :quote="c.quote" :status="c.status" :citation="c" :lines="3" />
          </template>
          <template v-if="answering === q.eventId" #note>
            <ChairComposer :run="run" :passage="null" :target="q" kind="answer" @sent="onAnswered" @cancel="answering = null" />
          </template>
          <template v-else #actions>
            <PButton size="sm" @click="answering = q.eventId">Answer</PButton>
          </template>
        </PExchange>
      </li>
    </ul>
    <p v-if="lastAnswer" class="line" role="status">
      <span class="pn-sign pn-sign--ink" aria-hidden="true" />
      Your answer is in the record. {{ lastAnswer.atGate ? 'It goes to the panel when you send your agenda.' : 'The panel sees it on its next step.' }}
    </p>
  </section>
</template>

<style scoped>
/* One line under the tabs: the paper needs the height. */
.bar {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: var(--pn-space-1) var(--pn-space-6);
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-surface);
  font-size: var(--pn-text-sm);
}

/* Held for you: the ink rule and your ground, the same as everything that is yours. */
.bar.held {
  background: var(--pn-ink-ground);
  box-shadow: inset var(--pn-edge) 0 0 var(--pn-ink);
}

.top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px var(--pn-space-4);
  min-height: 36px;
}

.ready {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 28px;
  color: var(--pn-ink);
  font-weight: 650;
  text-decoration: none;
}

.ready:hover {
  text-decoration: underline;
}

.ready:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}

.work {
  flex: 1 1 16rem;
  min-width: 0;
}

.toggle {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  min-height: 28px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
}

.toggle:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}

.line {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 500;
  color: var(--pn-ink);
}

.questions {
  list-style: none;
  margin: 0;
  padding: 0;
  max-width: 860px;
}


.questions {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding-bottom: var(--pn-space-2);
}

.q {
  line-height: 1.5;
  overflow-wrap: anywhere;
}

@media (max-width: 700px) {
  .bar {
    padding-inline: var(--pn-space-4);
  }
}
</style>
