<script setup lang="ts">
// Every batch, newest first, with how far each has got.
import { onMounted, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PProgress from '../../../kernel/ui/PProgress.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import PVirtualList from '../../../kernel/ui/PVirtualList.vue'
import { formatWhen } from '../../../kernel/ui/status'
import { roleLabel } from '../format'
import { useReviewStore } from '../store'
import type { Batch } from './model'
import { useBatchStore } from './store'

const batches = useBatchStore()
const review = useReviewStore()
const router = useRouter()
const rows = shallowRef<Batch[] | null>(null)
const error = ref<string | null>(null)
const programName = (id: string) => review.programs.find((p) => p.programId === id)?.name ?? id
const total = (b: Batch) => Object.values(b.counts).reduce((a, n) => a + n, 0)

function state(b: Batch): { status: string; label: string } {
  if (b.running) return { status: 'running', label: `Running, ${b.concurrency ?? 1} at a time` }
  if (b.counts.failed || b.counts.stopped) return { status: 'paused', label: 'Stopped with unfinished items' }
  if ((b.counts.completed ?? 0) === total(b)) return { status: 'completed', label: 'Done' }
  return { status: 'pending', label: 'Not running' }
}

async function load(): Promise<void> {
  try {
    rows.value = await batches.list()
    error.value = null
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.message : String(cause)
  }
}

onMounted(() => {
  void load()
  if (!review.programs.length) void review.loadPrograms()
})
</script>

<template>
  <PPage title="Batches" :crumbs="[{ label: 'Papers', to: '/review' }]">
    <template #meta><span v-if="rows?.length">{{ rows.length }} {{ rows.length === 1 ? 'batch' : 'batches' }}</span></template>
    <template v-if="rows?.length" #primary><PButton variant="primary" icon="plus" :to="{ name: 'review-batch-new' }">Start a batch</PButton></template>

    <PEmpty v-if="error" title="Could not load batches" tone="bad" icon="alert">
      {{ error }}
      <template #actions><PButton size="sm" @click="load">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="!rows" :lines="5" />
    <PEmpty v-else-if="!rows.length" title="No batches yet" icon="runs">
      A batch reviews a whole folder of submissions under one program, then ranks them in a cohort table.
      <template #actions><PButton variant="primary" icon="plus" :to="{ name: 'review-batch-new' }">Start a batch</PButton></template>
    </PEmpty>
    <div v-else class="pn-scroll-x">
      <PVirtualList
        :items="rows"
        mode="table"
        table-class="pn-table pn-table--stack"
        :colspan="6"
        :estimate-size="60"
        :key-of="(b) => b.batchId"
      >
        <template #head>
          <tr>
            <th>Batch</th>
            <th>Program</th>
            <th>Role</th>
            <th class="r">Done</th>
            <th>State</th>
            <th class="r">Started</th>
          </tr>
        </template>
        <template #default="{ item: b }">
          <tr class="is-link" @click="router.push({ name: 'review-batch', params: { batchId: b.batchId } })">
            <td data-label="Batch" class="title pn-cell-bare">
              <RouterLink :to="{ name: 'review-batch', params: { batchId: b.batchId } }" @click.stop>{{ b.label }}</RouterLink>
              <span class="pn-mono pn-faint id">{{ b.batchId }}</span>
            </td>
            <td data-label="Program" class="pn-cell-meta">{{ programName(b.programId) }}</td>
            <td data-label="Role" class="pn-cell-meta">{{ roleLabel(b.role) }}</td>
            <td data-label="Done" class="r pn-num pn-cell-meta">{{ b.counts.completed ?? 0 }} of {{ total(b) }}<span class="pn-stack-only"> done</span><span v-if="b.counts.failed" class="bad"> · {{ b.counts.failed }} failed</span></td>
            <td data-label="State" class="pn-cell-bare"><PProgress v-if="b.running" :label="state(b).label" :done="b.counts.completed ?? 0" :total="total(b)" /><PStatus v-else :status="state(b).status" :label="state(b).label" /></td>
            <td data-label="Started" class="r pn-faint pn-cell-meta">{{ formatWhen(b.createdAt) }}</td>
          </tr>
        </template>
      </PVirtualList>
    </div>
  </PPage>
</template>

<style scoped>
.title a {
  color: var(--pn-text);
  font-weight: 550;
}

.id {
  display: block;
  font-size: var(--pn-text-xs);
}

.r {
  text-align: right;
  white-space: nowrap;
}

.bad {
  color: var(--pn-danger);
}
.pn-mono { font-size: var(--pn-text-xs); }
@media (max-width: 600px) {
  .r { text-align: left; white-space: normal; }
}
</style>
