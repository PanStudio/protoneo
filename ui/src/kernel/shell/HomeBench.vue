<script setup lang="ts">
// Home's second lane (spec 09, Home): what the machines are doing, in pencil.
// Runs at work first, then the ones that stopped on their own, then the
// latest counts. Nothing here asks for a decision; that is the first lane's.
import { computed, onMounted } from 'vue'
import { runWords } from '../run/display'
import { useRunsStore } from '../stores/runs'
import { useWaitingStore } from '../stores/waiting'
import PIcon from '../ui/PIcon.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PWorking from '../ui/PWorking.vue'
import { formatWhen } from '../ui/status'

const runs = useRunsStore()
// The runs at work are read with what waits on you; until then "idle" is a guess.
const waiting = useWaitingStore()
const active = computed(() => runs.active.slice(0, 5))
const stopped = computed(() => runs.items.filter((r) => ['failed', 'interrupted'].includes(r.status)).slice(0, 4))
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
  <aside class="bench" aria-labelledby="bench-h">
    <h2 id="bench-h" class="lane"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />In the background</h2>

    <PSkeleton v-if="waiting.status !== 'ready' && !active.length" :lines="3" />
    <ul v-else-if="active.length" class="working">
      <li v-for="r in active" :key="r.runId" class="w pn-open-row">
        <RouterLink :to="{ name: 'run', params: { runId: r.runId } }" class="pn-cover" :aria-label="`Open ${r.title || r.runId}`" />
        <PWorking :label="r.title || r.runId" :since="r.startedAt" />
      </li>
    </ul>
    <p v-else class="idle"><span class="rest" aria-hidden="true" />The machines are idle. A run you start works here while you do something else.</p>

    <section v-if="stopped.length" class="stopped" aria-labelledby="stopped-h">
      <h3 id="stopped-h">Stopped on their own</h3>
      <ul>
        <li v-for="r in stopped" :key="r.runId" class="s pn-open-row" :title="runWords(r.status, r.error, r.stopReason).detail">
          <RouterLink :to="{ name: 'run', params: { runId: r.runId } }" class="t pn-cover">{{ r.title || r.runId }}</RouterLink>
          <span class="m"><span class="why">{{ runWords(r.status, r.error, r.stopReason).label }}</span><span class="when">{{ formatWhen(r.createdAt) }}</span></span>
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
/* The machines' lane: set on pencil ground, ruled off from your lane by a hatched edge. */
.bench {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  min-width: 0;
  padding: var(--pn-space-5) var(--pn-space-5) var(--pn-space-4);
  border-radius: var(--pn-radius-md);
  background: var(--pn-pencil-ground);
}

.bench::before {
  content: '';
  position: absolute;
  inset: 0 0 auto;
  height: 4px;
  border-radius: var(--pn-radius-md) var(--pn-radius-md) 0 0;
  background: var(--pn-hatch);
  background-size: 14px 14px;
}

.lane {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
  font-weight: 650;
  color: var(--pn-text-muted);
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

.idle {
  display: flex;
  gap: var(--pn-space-3);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  color: var(--pn-text-muted);
}

.rest {
  flex: none;
  width: 14px;
  height: 14px;
  margin-top: 3px;
  border-radius: 3px;
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.stopped h3 {
  padding-bottom: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  color: var(--pn-text-faint);
}

.s {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: var(--pn-space-2) 0;
  border-top: 1px solid var(--pn-border);
}

.s .t {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  overflow: hidden;
  font-size: var(--pn-text-sm);
  line-height: 1.35;
  color: var(--pn-text-muted);
}

.s .t:hover {
  text-decoration: none;
  color: var(--pn-text);
}

.m {
  display: flex;
  gap: var(--pn-space-3);
  font-size: var(--pn-text-xs);
}

.why {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--pn-danger);
}

.why::before {
  content: '';
  display: inline-block;
  width: 6px;
  height: 6px;
  margin-right: 6px;
  border-radius: 50%;
  background: var(--pn-danger);
  vertical-align: 1px;
}

.when {
  flex: none;
  color: var(--pn-text-faint);
}

.counts {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px var(--pn-space-3);
  padding-top: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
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
  color: var(--pn-text);
  font-weight: 650;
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
