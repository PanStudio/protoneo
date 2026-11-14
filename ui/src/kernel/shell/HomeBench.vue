<script setup lang="ts">
// Home's second lane (spec 09, Home): a note in the sheet's margin about what
// the machines are doing, in pencil.
// Runs at work first, then the ones that stopped on their own, then the
// latest counts. Nothing here asks for a decision; that is the first lane's.
import { computed, onMounted } from 'vue'
import { runWords } from '../run/display'
import { useConnectionStore } from '../stores/connection'
import { useRunsStore } from '../stores/runs'
import { useWaitingStore } from '../stores/waiting'
import PIcon from '../ui/PIcon.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PWorking from '../ui/PWorking.vue'
import { formatWhen } from '../ui/status'
import { stillStopped } from './bench'

const runs = useRunsStore()
// The runs at work are read with what waits on you; until then "idle" is a guess.
const waiting = useWaitingStore()
const connection = useConnectionStore()
// The runs at work, then what the apps' machines do outside a run, such as a report being written.
const active = computed(() =>
  [
    ...runs.active.map((r) => ({ id: r.runId, title: r.title || r.runId, since: r.startedAt, to: { name: 'run', params: { runId: r.runId } } })),
    ...waiting.working.map((w) => ({ id: w.id, title: w.title, since: w.since ?? null, to: w.to })),
  ].slice(0, 5),
)
const stopped = computed(() => stillStopped(runs.items).slice(0, 4))
// The footnote marks, in a compositor's order; there are never more than four.
const marks = ['†', '‡', '§', '¶']
const known = computed(() => runs.status === 'ready' || runs.items.length > 0)
const count = (states: string[]) => runs.items.filter((r) => states.includes(r.status)).length
const counts = computed(() => [
  { id: 'done', n: count(['completed']), label: 'finished', to: { name: 'runs', query: { status: 'completed' } } },
  { id: 'stopped', n: count(['failed']), label: 'stopped', to: { name: 'runs', query: { status: 'failed' } } },
  { id: 'interrupted', n: count(['interrupted']), label: 'interrupted', to: { name: 'runs', query: { status: 'interrupted' } } },
  { id: 'paused', n: count(['paused']), label: 'paused by you', to: { name: 'runs', query: { status: 'paused' } } },
])

onMounted(() => {
  // A filtered list left behind by the runs page would skew the counts.
  if (runs.status === 'idle' || runs.filters.status || runs.filters.app) void runs.load({})
})
</script>

<template>
  <aside class="bench pn-note" aria-labelledby="bench-h">
    <h2 id="bench-h" class="lane"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />In the background</h2>

    <PSkeleton v-if="waiting.status !== 'ready' && !active.length" :lines="3" />
    <ul v-else-if="active.length" class="working">
      <li v-for="r in active" :key="r.id" class="w pn-open-row">
        <RouterLink :to="r.to" class="pn-cover" :aria-label="`Open ${r.title}`" />
        <PWorking :label="r.title" :since="r.since" />
      </li>
    </ul>
    <p v-else-if="connection.lost" class="idle">What the machines are doing is not known while the server does not answer.</p>
    <p v-else class="idle">The machines are idle. A run you start works here while you do something else.</p>

    <section v-if="stopped.length" class="stopped" aria-labelledby="stopped-h">
      <h3 id="stopped-h">Stopped on their own</h3>
      <ul>
        <li v-for="(r, i) in stopped" :key="r.runId" class="s pn-open-row" :title="runWords(r.status, r.error, r.stopReason).detail">
          <span class="mark" aria-hidden="true">{{ marks[i] }}</span>
          <RouterLink :to="{ name: 'run', params: { runId: r.runId } }" class="t pn-cover">{{ r.title || r.runId }}</RouterLink>
          <span class="m"><span class="why">{{ runWords(r.status, r.error, r.stopReason).label }}</span><time v-if="r.createdAt" class="when pn-mono" :datetime="r.createdAt">{{ formatWhen(r.createdAt) }}</time></span>
        </li>
      </ul>
    </section>

    <footer v-if="known" class="counts">
      <p>
        <template v-for="(c, i) in counts" :key="c.id">
          <RouterLink v-if="c.n" :to="c.to" class="c"><b class="pn-num">{{ c.n }}</b> {{ c.label }}</RouterLink>
          <span v-if="c.n && counts.slice(i + 1).some((x) => x.n)" class="dot" aria-hidden="true">·</span>
        </template>
      </p>
      <span v-if="runs.nextCursor" class="of">Of the latest {{ runs.items.length }} runs</span>
      <RouterLink :to="{ name: 'runs' }" class="all">All runs <PIcon name="right" :size="14" /></RouterLink>
    </footer>
  </aside>
</template>

<style scoped>
/* A note in the sheet's margin (.pn-note), not a card on it: the runs that
   stopped are keyed like footnotes. */
.bench {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  min-width: 0;
  padding-block: 2px var(--pn-space-2);
}

.lane {
  position: relative;
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-md);
  font-style: italic;
  font-weight: 460;
  line-height: 1.25;
  color: var(--pn-text-muted);
}

/* The pencil sign sits on the rule itself, a tab at the note's head. */
.lane .pn-sign {
  position: absolute;
  top: 0.5lh;
  left: calc(-1 * var(--note-gutter) - 1.5px);
  translate: -50% -50%;
  background: var(--pn-hatch-fine), var(--pn-bg);
}

.working,
.stopped ul {
  list-style: none;
  margin: 0;
  padding: 0;
}

.w {
  position: relative;
  padding: var(--pn-space-3) 0;
  border-bottom: 1px dashed var(--pn-pencil-line);
}

.w:first-child {
  padding-top: 0;
}

.idle,
.stopped h3,
.counts p {
  font-family: var(--pn-font-display);
  font-style: italic;
}

.idle {
  max-width: 34ch;
  font-size: var(--pn-text-sm);
  line-height: 1.55;
  color: var(--pn-text-muted);
}

.stopped {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.stopped h3 {
  font-size: var(--pn-text-sm);
  font-weight: 460;
  color: var(--pn-text-faint);
}

.stopped ul {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.s {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: baseline;
  gap: 2px var(--pn-space-3);
  padding-block: 2px;
}

/* The mark hangs in the gutter, so every title starts on the same line. */
.mark {
  position: absolute;
  top: 2px;
  right: calc(100% + var(--pn-space-2));
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-md);
  line-height: 1.2;
  color: var(--pn-text-muted);
}

.s .t {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  overflow: hidden;
  font-size: var(--pn-text-sm);
  line-height: 1.35;
  color: var(--pn-text);
}

.s .t:hover {
  text-decoration: none;
}

/* Keyed like a footnote: the title and its time on one line, why it stopped
   under them at full width, so the reason is never cut short. */
.m {
  display: contents;
  font-size: var(--pn-text-xs);
}

.why {
  grid-column: 1 / -1;
  color: var(--pn-danger);
  text-wrap: pretty;
}

.when {
  grid-row: 1;
  grid-column: 2;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

/* The tally closes the note under a short footnote rule. */
.counts {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px var(--pn-space-3);
  padding-top: var(--pn-space-3);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.counts::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  width: 3rem;
  border-top: 1px solid var(--pn-border-strong);
}

.counts p {
  display: flex;
  flex-wrap: wrap;
  gap: 0 var(--pn-space-2);
}

.c {
  color: var(--pn-text-muted);
}

.c b {
  font-style: normal;
  font-weight: 600;
  color: var(--pn-text);
}

.dot,
.of {
  color: var(--pn-text-faint);
}

.of {
  font-size: var(--pn-text-xs);
}

.all {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
  font-weight: 550;
}
</style>
