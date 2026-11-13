<script setup lang="ts">
// The review app's panel on Home (spec 09, Home): who holds your papers. One
// strip splits them between you (ink), the panel (pencil), stopped and done;
// the papers not waiting on you follow, since the ones that are lead Home in
// its first lane.
import { computed, onMounted, shallowRef } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import type { Job } from './api'
import { type QueueOverview } from './queue/format'
import { mergePapers, paperGroup, stageSummary, type PaperGroup } from './queue/papers'
import StageMeter from './queue/StageMeter.vue'
import { useQueueStore } from './queue/store'

const queue = useQueueStore()
const overview = shallowRef<QueueOverview | null>(null)
const jobs = shallowRef<Job[]>([])
const error = shallowRef<string | null>(null)
const papers = computed(() => mergePapers(overview.value?.needs_you ?? [], jobs.value))
const HOLDERS: { id: PaperGroup; label: string }[] = [
  { id: 'yours', label: 'with you' },
  { id: 'panel', label: 'with the panel' },
  { id: 'stopped', label: 'stopped' },
  { id: 'done', label: 'done' },
]
const held = computed(() => HOLDERS.map((h) => ({ ...h, n: papers.value.filter((p) => paperGroup(p) === h.id).length })))
const others = computed(() => papers.value.filter((p) => paperGroup(p) !== 'yours').slice(0, 4))
const yours = computed(() => held.value[0]!.n)
const href = (item: { job_id?: string | null; submission_id: string }) => (item.job_id ? `/review/jobs/${item.job_id}` : `/review/submissions/${item.submission_id}`)
const LIVE = ['panel', 'debate', 'drafting', 'preparing']

async function load(): Promise<void> {
  try {
    const [next, records] = await Promise.all([queue.overview(), queue.jobs()])
    overview.value = next
    jobs.value = records
    error.value = null
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    error.value = cause.detail ?? cause.message
  }
}
onMounted(load)
</script>

<template>
  <section class="papers" aria-labelledby="rev-h">
    <header class="pn-section-head">
      <div>
        <h2 id="rev-h">Papers</h2>
        <p v-if="overview">{{ papers.length }} in {{ overview.programs.length }} program{{ overview.programs.length === 1 ? '' : 's' }}</p>
      </div>
      <RouterLink :to="{ name: 'review-queue' }">All papers</RouterLink>
      <PButton icon="plus" :to="{ name: 'review-new' }">Add papers</PButton>
    </header>

    <PEmpty v-if="error" title="Could not load papers" tone="bad" icon="alert">{{ error }}<template #actions><PButton @click="load">Reload papers</PButton></template></PEmpty>
    <PSkeleton v-else-if="!overview" :lines="3" />
    <PEmpty v-else-if="!papers.length" title="No papers yet" icon="document">
      Add a paper and pick a program. The panel reads it against the program's criteria, then hands it to you.
    </PEmpty>
    <template v-else>
      <div class="hold" role="img" :aria-label="held.filter((h) => h.n).map((h) => `${h.n} ${h.label}`).join(', ')">
        <span v-for="h in held.filter((x) => x.n)" :key="h.id" :class="['seg', h.id]" :style="{ flexGrow: h.n }" />
      </div>
      <ul class="legend">
        <li v-for="h in held" :key="h.id" :class="[h.id, { none: !h.n }]"><span class="key" aria-hidden="true" /><b class="pn-num">{{ h.n }}</b> {{ h.label }}</li>
      </ul>

      <ul v-if="others.length" class="rows">
        <li v-for="item in others" :key="item.submission_id" class="row pn-open-row">
          <RouterLink class="name pn-source-title pn-cover" :to="href(item)">{{ item.title || item.packet_key }}</RouterLink>
          <StageMeter :summary="stageSummary(item)" :failed="item.stage === 'failed'" :live="item.runStatus !== 'paused' && LIVE.includes(item.stage)" class="meter" />
          <PIcon class="pn-chev" name="right" :size="16" />
        </li>
      </ul>
      <p v-else-if="yours" class="note">Every paper is with you. They lead this page, in the order to take them.</p>
    </template>
  </section>
</template>

<style scoped>
.papers {
  display: flex;
  flex-direction: column;
}

/* Who holds the papers, as one strip: ink is yours, pencil the panel's. */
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
  transition: flex-grow var(--pn-dur-3) var(--pn-ease);
}

.seg.yours,
.legend .yours .key {
  background: var(--pn-ink);
}

.seg.panel,
.legend .panel .key {
  background: var(--pn-hatch);
  background-size: 10px 10px;
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.seg.panel {
  animation: pn-march var(--pn-dur-march) linear infinite;
}

.seg.stopped,
.legend .stopped .key {
  background: var(--pn-danger);
}

.seg.done,
.legend .done .key {
  background: var(--pn-graphite);
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2) var(--pn-space-5);
  margin: var(--pn-space-3) 0 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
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

.legend .none {
  color: var(--pn-text-faint);
}

.legend .none b {
  color: var(--pn-text-faint);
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
  list-style: none;
  margin: var(--pn-space-5) 0 0;
  padding: 0;
}

.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(150px, 200px) 16px;
  align-items: center;
  gap: var(--pn-space-4);
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

.row:first-child {
  border-top: 1px solid var(--pn-border);
}

.name {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  line-height: 1.3;
  text-wrap: pretty;
}

.name:hover {
  text-decoration: none;
}

.note {
  margin-top: var(--pn-space-4);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

@media (prefers-reduced-motion: reduce) {
  .seg.panel {
    animation: none;
  }
}

@container shell-main (max-width: 700px) {
  .row {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-2);
  }

  .row .pn-chev {
    display: none;
  }
}
</style>
