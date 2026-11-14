<script setup lang="ts">
// The decision app's panel on Home: who holds your decisions, as one strip (ink
// is yours, pencil the panel's), then the latest few with whose move each is.
import { computed, onMounted } from 'vue'
import type { RunInfo } from '../../kernel/run/adapters'
import { runWords } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PHolders, { type HolderTone } from '../../kernel/ui/PHolders.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { formatWhen } from '../../kernel/ui/status'
import { byUrgency, decisionAsk, decisionChosen, decisionLane, type DecisionLane } from './lanes'
import { useDecisionStore } from './store'

const store = useDecisionStore()
// The runs and choices are all this panel shows; the shell's waiting lane reads them too.
onMounted(() => {
  if (store.status === 'idle' && store.runsStatus === 'idle') void store.refresh().catch(() => undefined)
})

const HOLDERS: { id: DecisionLane; label: string; tone: HolderTone }[] = [
  { id: 'yours', label: 'with you', tone: 'yours' },
  { id: 'work', label: 'with the panel', tone: 'work' },
  { id: 'decided', label: 'decided', tone: 'done' },
  { id: 'stopped', label: 'stopped', tone: 'stopped' },
]
const lane = (r: RunInfo) => decisionLane(r, store.choiceOf(r.runId))
const held = computed(() => HOLDERS.map((h) => ({ ...h, n: store.runs.filter((r) => lane(r) === h.id).length })))
// Yours first, then the newest of the rest.
const recent = computed(() => {
  const yours = store.runs.filter((r) => lane(r) === 'yours').sort(byUrgency)
  return [...yours, ...store.runs.filter((r) => lane(r) !== 'yours')].slice(0, 4)
})
const to = (r: RunInfo) => `/decision/runs/${r.runId}`
const count = computed(() => store.runs.length)
</script>

<template>
  <section class="decisions" aria-labelledby="dec-home-h">
    <header class="pn-section-head">
      <div>
        <h2 id="dec-home-h">Decisions</h2>
        <p v-if="count">{{ count }} {{ count === 1 ? 'decision record' : 'decision records' }} put to a panel</p>
      </div>
      <RouterLink to="/decision">All decisions</RouterLink>
      <PButton icon="plus" to="/decision/new">Start a decision</PButton>
    </header>

    <PEmpty v-if="store.error && !store.runs.length" title="The decisions did not load" tone="bad" :retry="() => store.load()" retry-label="Load them again">
      {{ store.error.message }}
    </PEmpty>
    <PSkeleton v-else-if="store.status !== 'ready' && store.runsStatus !== 'ready' && !store.runs.length" :lines="3" />
    <PEmpty v-else-if="!store.runs.length" title="No decisions yet." icon="scale">
      Put a decision record to a panel: it argues the options and proposes one. The choice stays yours.
    </PEmpty>
    <template v-else>
      <PHolders class="holders" :groups="held" />

      <ul class="rows">
        <li v-for="r in recent" :key="r.runId" class="row pn-open-row">
          <RouterLink class="name pn-source-title pn-cover" :to="to(r)">{{ r.title || r.runId }}</RouterLink>
          <span class="m">
            <span v-if="lane(r) === 'yours'" class="yours">{{ decisionAsk(r).say }}</span>
            <PWorking v-else-if="lane(r) === 'work'" inline :state="r.status === 'running' ? 'working' : 'queued'" :label="r.status === 'running' ? 'The panel is arguing' : 'Waiting for a machine'" :since="r.startedAt" />
            <span v-else-if="lane(r) === 'decided'" class="done">{{ decisionChosen(r, store.choiceOf(r.runId)) }}</span>
            <PStatus v-else :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" />
            <time v-if="r.createdAt" class="when pn-mono" :datetime="r.createdAt">{{ formatWhen(r.createdAt) }}</time>
          </span>
          <PIcon class="pn-chev" name="right" :size="16" />
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
.decisions {
  display: flex;
  flex-direction: column;
  container: decision-home / inline-size;
}

.holders {
  margin-top: var(--pn-space-5);
}

.rows {
  margin: var(--pn-space-5) 0 0;
  padding: 0;
  list-style: none;
}

.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(150px, auto) 16px;
  align-items: center;
  gap: var(--pn-space-4);
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

.row:first-child {
  border-top: 1px solid var(--pn-border);
}

.name {
  overflow: hidden;
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.name:hover {
  text-decoration: none;
}

.yours {
  color: var(--pn-ink);
  font-size: var(--pn-text-sm);
  font-weight: 600;
}

.done {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

/* The state, then when: the same record put twice reads apart by its time. */
.m {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-3);
  min-width: 0;
}

.when {
  flex: none;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

/* Record titles run long: under a narrow column the state goes under the title. */
@container decision-home (max-width: 560px) {
  .row {
    grid-template-columns: minmax(0, 1fr) 16px;
    gap: var(--pn-space-1) var(--pn-space-3);
  }

  .row > .m {
    grid-column: 1;
    grid-row: 2;
    justify-content: space-between;
  }

  .row .pn-chev {
    grid-column: 2;
    grid-row: 1 / span 2;
  }
}
</style>
