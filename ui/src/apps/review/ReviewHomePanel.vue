<script setup lang="ts">
// The review app's panel on the kernel home page: the papers across every
// program's queue that are waiting for the human.
import { computed, onMounted, shallowRef } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import type { Job } from './api'
import { type QueueOverview } from './queue/format'
import { mergePapers, paperStatus, withPaperDetails } from './queue/papers'
import QueueAction from './queue/QueueAction.vue'
import { useQueueStore } from './queue/store'
import { usePaperDetails } from './queue/usePaperDetails'

const queue = useQueueStore()
const overview = shallowRef<QueueOverview | null>(null)
const jobs = shallowRef<Job[]>([])
const error = shallowRef<string | null>(null)
const records = computed(() => mergePapers(overview.value?.needs_you ?? [], jobs.value))
const needingDetails = computed(() =>
  records.value.slice(0, 4).filter((r) => !r.author && r.stage === 'your_review'),
)
const { details } = usePaperDetails(needingDetails)
const papers = computed(() => records.value.map((i) => withPaperDetails(i, details.value[i.job_id ?? ''])))
const needsYou = computed(() => papers.value.filter((p) => p.needs_you).length)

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
  <section class="panel" aria-labelledby="rev-h">
    <header class="pn-section-head">
      <div>
        <h2 id="rev-h">Papers</h2>
        <p v-if="overview">{{ papers.length }} paper{{ papers.length === 1 ? '' : 's' }}<template v-if="needsYou"> · {{ needsYou }} need{{ needsYou === 1 ? 's' : '' }} you</template></p>
      </div>
      <RouterLink :to="{ name: 'review-queue' }">All papers</RouterLink>
      <PButton v-if="papers.length" variant="primary" icon="plus" :to="{ name: 'review-new' }">Add papers</PButton>
    </header>

    <PEmpty v-if="error" title="Could not load papers" tone="bad" icon="alert">{{ error }}<template #actions><PButton @click="load">Reload papers</PButton></template></PEmpty>
    <PSkeleton v-else-if="!overview" :lines="3" />
    <PEmpty v-else-if="!papers.length" title="No papers yet" icon="document">
      Add a paper to read it against a program's criteria.
      <template #actions><PButton variant="primary" :to="{ name: 'review-new' }">Add papers</PButton></template>
    </PEmpty>
    <ul v-else class="rows">
      <li v-for="item in papers.slice(0, 4)" :key="item.submission_id" class="row">
        <div class="title">
          <RouterLink class="name pn-source-title" :to="item.job_id ? `/review/jobs/${item.job_id}` : `/review/submissions/${item.submission_id}`">{{ item.title || item.packet_key }}</RouterLink>
          <span class="meta"><PStatus v-bind="paperStatus(item)" /><span class="pn-mono pn-faint">{{ item.program_id }}</span></span>
        </div>
        <QueueAction :item="item" :details="details[item.job_id ?? '']" />
      </li>
    </ul>
  </section>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
}

.rows {
  list-style: none;
  margin: 0;
  padding: 0;
}

.row {
  display: flex;
  align-items: center;
  gap: var(--pn-space-5);
  flex-wrap: wrap;
  padding: 16px 0;
  border-bottom: 1px solid var(--pn-border);
}

.title {
  flex: 1;
  min-width: min(100%, 280px);
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.name {
  color: var(--pn-text);
  font-size: var(--pn-text-lg);
  text-wrap: pretty;
}

.name:hover {
  color: var(--pn-accent);
  text-decoration: none;
}

.meta {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  font-size: 12.5px;
}

.meta .pn-mono {
  font-size: 12px;
}
</style>
