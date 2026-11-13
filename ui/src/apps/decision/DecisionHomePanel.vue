<script setup lang="ts">
// The decision app's panel on Home: who holds your decisions, as one strip (ink
// is yours, pencil the panel's), then the latest few with whose move each is.
import { computed, onMounted } from 'vue'
import type { RunInfo } from '../../kernel/run/adapters'
import { runWords } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { byUrgency, decisionAsk, decisionChosen, decisionLane, type DecisionLane } from './lanes'
import { useDecisionStore } from './store'

const store = useDecisionStore()
onMounted(() => {
  if (store.status === 'idle') void store.load()
})

const HOLDERS: { id: DecisionLane; label: string }[] = [
  { id: 'yours', label: 'with you' },
  { id: 'work', label: 'with the panel' },
  { id: 'decided', label: 'decided' },
  { id: 'stopped', label: 'stopped' },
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

    <PEmpty v-if="store.error && !store.runs.length" title="The decisions did not load" tone="bad">
      {{ store.error.message }}<template #actions><PButton @click="store.load()">Load them again</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="store.status !== 'ready' && !store.runs.length" :lines="3" />
    <PEmpty v-else-if="!store.runs.length" title="No decisions yet." icon="scale">
      Put a decision record to a panel: it argues the options and proposes one. The choice stays yours.
    </PEmpty>
    <template v-else>
      <div class="hold" role="img" :aria-label="held.filter((h) => h.n).map((h) => `${h.n} ${h.label}`).join(', ')">
        <span v-for="h in held.filter((x) => x.n)" :key="h.id" :class="['seg', h.id]" :style="{ flexGrow: h.n }" />
      </div>
      <ul class="legend">
        <li v-for="h in held" :key="h.id" :class="[h.id, { none: !h.n }]"><span class="key" aria-hidden="true" /><b class="pn-num">{{ h.n }}</b> {{ h.label }}</li>
      </ul>

      <ul class="rows">
        <li v-for="r in recent" :key="r.runId" class="row pn-open-row">
          <RouterLink class="name pn-source-title pn-cover" :to="to(r)">{{ r.title || r.runId }}</RouterLink>
          <span v-if="lane(r) === 'yours'" class="yours">{{ decisionAsk(r).say }}</span>
          <PWorking v-else-if="lane(r) === 'work'" inline :state="r.status === 'running' ? 'working' : 'queued'" :label="r.status === 'running' ? 'The panel is arguing' : 'Waiting for a machine'" :since="r.startedAt" />
          <span v-else-if="lane(r) === 'decided'" class="done">{{ decisionChosen(r, store.choiceOf(r.runId)) }}</span>
          <PStatus v-else :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" />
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

/* Who holds the decisions, as one strip: ink is yours, pencil the panel's. */
.hold {
  display: flex;
  gap: 3px;
  height: 14px;
  margin-top: var(--pn-space-5);
}

.seg {
  flex-basis: 0;
  min-width: 8px;
  border-radius: 3px;
}

.seg.yours,
.legend .yours .key {
  background: var(--pn-ink);
}

.seg.work,
.legend .work .key {
  background: var(--pn-hatch);
  background-size: 10px 10px;
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.seg.work {
  animation: pn-march var(--pn-dur-march) linear infinite;
}

.seg.decided,
.legend .decided .key {
  background: var(--pn-graphite);
}

.seg.stopped,
.legend .stopped .key {
  background: var(--pn-danger);
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2) var(--pn-space-5);
  margin: var(--pn-space-3) 0 0;
  padding: 0;
  list-style: none;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.legend li {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.legend b {
  color: var(--pn-text);
  font-weight: 650;
}

.legend .yours b {
  color: var(--pn-ink);
}

.legend .none,
.legend .none b {
  color: var(--pn-text-faint);
}

.legend .none b {
  font-weight: 500;
}

.key {
  width: 10px;
  height: 10px;
  border-radius: 2px;
}

.legend .none .key {
  background: none;
  box-shadow: inset 0 0 0 1px var(--pn-border-strong);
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

@media (prefers-reduced-motion: reduce) {
  .seg.work {
    animation: none;
  }
}

/* Record titles run long: under a narrow column the state goes under the title. */
@container decision-home (max-width: 560px) {
  .row {
    grid-template-columns: minmax(0, 1fr) 16px;
    gap: var(--pn-space-1) var(--pn-space-3);
  }

  .row > :not(.name, .pn-chev) {
    grid-column: 1;
    grid-row: 2;
  }

  .row .pn-chev {
    grid-column: 2;
    grid-row: 1 / span 2;
  }
}
</style>
