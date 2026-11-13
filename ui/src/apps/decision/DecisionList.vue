<script setup lang="ts">
// Decision runs on this server, newest first, and the programs a new one can
// use. What waits on you leads; then what the machines hold; then what is done.
import { computed, onMounted } from 'vue'
import type { RunInfo } from '../../kernel/run/adapters'
import { runWords, seriesColor, stopReasonText } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision from '../../kernel/ui/PDecision.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { formatWhen } from '../../kernel/ui/status'
import { useDecisionStore } from './store'

const store = useDecisionStore()
onMounted(() => void store.load())

const WAITS = new Set(['awaiting_human', 'paused'])
const WORKS = new Set(['created', 'queued', 'running'])
const waiting = computed(() => store.runs.filter((r) => WAITS.has(r.status)))
const first = computed(() => waiting.value[0] ?? null)
const groups = computed(() => [
  { id: 'waits', title: 'Waiting on you', lede: 'The panel holds until you answer.', list: waiting.value },
  { id: 'works', title: 'At work', lede: 'Panels still reading or arguing. Nothing here needs you yet.', list: store.runs.filter((r) => WORKS.has(r.status)) },
  {
    id: 'done',
    title: 'Done',
    lede: 'Finished panels propose an option and say whether the record supports its choice. The decision stays yours.',
    list: store.runs.filter((r) => !WAITS.has(r.status) && !WORKS.has(r.status)),
  },
].filter((g) => g.list.length))

function to(r: RunInfo): string {
  return `/decision/runs/${r.runId}`
}

function finishedNote(r: RunInfo): string {
  if (r.status !== 'completed' || !r.stopReason) return ''
  const text = stopReasonText(r.stopReason)
  return text === 'Completed.' ? '' : text.replace(/^Completed\.\s*/, '')
}
</script>

<template>
  <PPage title="Decisions">
    <template #meta>A panel weighs a decision record: which option its evidence favors, and whether it supports the choice made. You decide.</template>
    <template v-if="store.runs.length" #primary>
      <PButton :variant="waiting.length ? 'secondary' : 'primary'" icon="plus" to="/decision/new">Start a decision</PButton>
    </template>

    <PEmpty v-if="store.status === 'error'" title="Could not load decisions" tone="bad">
      {{ store.error?.message }}
      <template #actions><PButton size="sm" variant="primary" @click="store.load()">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="store.status !== 'ready' && !store.runs.length" :lines="5" />
    <PEmpty v-else-if="!store.runs.length" title="No decisions yet">
      Upload a decision record, list its options and start a panel.
      <template #actions><PButton variant="primary" icon="plus" to="/decision/new">Start a decision</PButton></template>
    </PEmpty>
    <div v-else class="list">
      <PDecision
        v-if="first"
        :title="waiting.length === 1 ? `${first.title || first.runId} waits on you` : `${waiting.length} decisions wait on you`"
      >
        The panel stopped at a point that needs your answer before it goes on.
        <template #primary><PButton variant="primary" icon="right" :to="to(first)">Open {{ waiting.length === 1 ? 'it' : 'the first' }}</PButton></template>
      </PDecision>

      <section v-for="g in groups" :key="g.id" class="group" :aria-labelledby="`dl-${g.id}`">
        <header class="pn-section-head">
          <div>
            <h2 :id="`dl-${g.id}`">{{ g.title }}</h2>
            <span class="count pn-num">{{ g.list.length }}</span>
            <p>{{ g.lede }}</p>
          </div>
        </header>
        <ul class="rows" role="list">
          <li v-for="r in g.list" :key="r.runId" :class="['row', 'pn-open-row', `is-${g.id}`]">
            <div class="t">
              <RouterLink :to="to(r)" class="pn-cover name">{{ r.title || r.runId }}</RouterLink>
              <span class="pn-mono pn-faint id">{{ r.runId }}</span>
            </div>
            <div class="state">
              <PWorking
                v-if="g.id === 'works'" inline :state="r.status === 'running' ? 'working' : 'queued'"
                :label="r.status === 'running' ? 'The panel is deliberating' : 'Waiting for a machine'" :since="r.startedAt"
              />
              <span v-else-if="r.status === 'completed'" class="said"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />The panel has proposed</span>
              <PStatus v-else :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" />
              <span v-if="runWords(r.status, r.error, r.stopReason).detail" class="pn-mono pn-faint reason">{{ runWords(r.status, r.error, r.stopReason).detail }}</span>
              <span v-if="finishedNote(r)" class="pn-faint reason">{{ finishedNote(r) }}</span>
            </div>
            <span class="when pn-faint">{{ formatWhen(r.createdAt) }}</span>
            <PIcon name="right" :size="16" class="pn-chev" />
          </li>
        </ul>
      </section>
    </div>

    <section v-if="store.programs.length" class="group programs" aria-labelledby="dp-h">
      <header class="pn-section-head">
        <div>
          <h2 id="dp-h">Programs</h2>
          <p>How a decision panel is seated and how long it argues.</p>
        </div>
      </header>
      <article v-for="p in store.programs" :key="p.programId" class="prog">
        <div class="about">
          <h3>{{ p.name }} <span class="pn-mono pn-faint">{{ p.programId }}</span></h3>
          <p class="pn-muted">{{ p.description }}</p>
        </div>
        <dl class="facts">
          <dt>Assessors</dt>
          <dd>
            <span v-for="(a, i) in p.assessors" :key="a.roleId" class="pn-who" :style="{ '--who': seriesColor(i) }">{{ a.displayRole }}</span>
          </dd>
          <dt>Advocates</dt>
          <dd>One for each option</dd>
          <dt>Decides</dt>
          <dd>{{ p.adjudicator?.displayRole ?? 'A judge' }}, after {{ p.rounds }} {{ p.rounds === 1 ? 'round' : 'rounds' }} of argument</dd>
        </dl>
      </article>
    </section>
  </PPage>
</template>

<style scoped>
/* Ruled rows in three groups by who holds the work; programs below as a ruled ledger. */
.list {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  container: decision-list / inline-size;
}

.group {
  display: flex;
  flex-direction: column;
}

.count {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.pn-section-head p {
  flex-basis: 100%;
}

.rows {
  margin: 0;
  padding: 0;
  list-style: none;
}

.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 300px) 120px 16px;
  gap: var(--pn-space-4);
  align-items: baseline;
  padding: var(--pn-space-3) 0;
  border-bottom: 1px solid var(--pn-border);
}

.t {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.name {
  color: var(--pn-text);
  font-weight: 550;
  overflow-wrap: anywhere;
}

.name:hover {
  text-decoration: none;
}

.id,
.reason,
.pn-mono {
  font-size: var(--pn-text-xs);
}

.state {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  font-size: var(--pn-text-sm);
}

.said {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-text-muted);
}

.when {
  font-size: var(--pn-text-sm);
  text-align: right;
  white-space: nowrap;
}

.programs {
  margin-top: var(--pn-space-7);
}

.prog {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr);
  gap: var(--pn-space-3) var(--pn-space-6);
  padding: var(--pn-space-4) 0;
  border-bottom: 1px solid var(--pn-border);
}

.prog h3 {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-md);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.about p {
  margin-top: 2px;
  font-size: var(--pn-text-sm);
}

.facts {
  display: grid;
  grid-template-columns: 88px minmax(0, 1fr);
  gap: var(--pn-space-1) var(--pn-space-3);
  margin: 0;
  font-size: var(--pn-text-sm);
}

.facts dt {
  color: var(--pn-text-faint);
}

.facts dd {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 14px;
  margin: 0;
}

@container decision-list (max-width: 640px) {
  .row {
    grid-template-columns: minmax(0, 1fr) 16px;
    gap: var(--pn-space-1) var(--pn-space-3);
  }

  .t {
    grid-column: 1;
  }

  .state,
  .when {
    grid-column: 1;
  }

  .pn-chev {
    grid-column: 2;
    grid-row: 1;
  }

  .when {
    text-align: left;
  }
}

@media (max-width: 700px) {
  .prog {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
