<script setup lang="ts">
// The review app's panel on Home (spec 09, Home): who holds your papers. One
// strip splits them between you (ink), the panel (pencil), stopped and done;
// the papers not waiting on you follow, since the ones that are lead Home in
// its first lane.
import { computed, onMounted, shallowRef } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PHolders, { type HolderTone } from '../../kernel/ui/PHolders.vue'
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
const HOLDERS: { id: PaperGroup; label: string; tone: HolderTone }[] = [
  { id: 'yours', label: 'with you', tone: 'yours' },
  { id: 'panel', label: 'with the panel', tone: 'work' },
  { id: 'stopped', label: 'stopped', tone: 'stopped' },
  { id: 'done', label: 'done', tone: 'done' },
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
      <PHolders class="holders" :groups="held" />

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

.holders {
  margin-top: var(--pn-space-5);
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
