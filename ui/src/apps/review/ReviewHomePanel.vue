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
    <div class="top">
      <div class="col">
        <h2 id="rev-h">Papers</h2>
        <p v-if="overview" class="pn-muted">{{ papers.length }} papers<template v-if="needsYou"> · {{ needsYou }} need you</template></p>
      </div>
      <PButton v-if="papers.length" variant="primary" icon="plus" :to="{ name: 'review-new' }">Add papers</PButton>
    </div>

    <div>
      <div class="sub">
        <h3>Recent papers</h3>
        <RouterLink :to="{ name: 'review-queue' }">All papers</RouterLink>
      </div>
      <PEmpty v-if="error" title="Could not load papers" tone="bad" icon="alert">{{ error }}<template #actions><PButton @click="load">Reload papers</PButton></template></PEmpty>
      <PSkeleton v-else-if="!overview" :lines="3" />
      <PEmpty v-else-if="!papers.length" title="No papers yet" icon="document">
        Add a paper to read it against a program's criteria.
        <template #actions><PButton variant="primary" :to="{ name: 'review-new' }">Add papers</PButton></template>
      </PEmpty>
      <ul v-else class="rows">
        <li v-for="item in papers.slice(0, 4)" :key="item.submission_id" class="row">
          <div class="title">
            <span class="name">{{ item.title || item.packet_key }}</span>
          </div>
          <PStatus v-bind="paperStatus(item)" />
          <QueueAction :item="item" :details="details[item.job_id ?? '']" />
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
  gap: 36px;
}

.top {
  display: flex;
  gap: 12px;
  align-items: flex-end;
  flex-wrap: wrap;
}

.col {
  flex: 1;
  min-width: min(100%, 360px);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

h2 {
  font-size: var(--pn-text-lg);
}

.sub {
  display: flex;
  align-items: baseline;
  gap: 12px;
  padding-bottom: 8px;
  border-bottom: 2px solid var(--pn-text);
}

.sub h3 {
  font-size: var(--pn-text-sm);
  flex: 1;
}

.sub a {
  font-size: var(--pn-text-sm);
}

.rows {
  list-style: none;
  margin: 0;
  padding: 0;
}

.row {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  padding: 12px 0;
  border-bottom: 1px solid var(--pn-border);
}

.title {
  flex: 1;
  min-width: min(100%, 280px);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.name {
  font-weight: 500;
}
</style>
