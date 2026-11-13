<script setup lang="ts">
// Every run on this server, for any app, newest first, with filters and a
// resume action for paused runs.
import { computed, onMounted, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { useAppsStore } from '../stores/apps'
import { useRunStore } from '../stores/run'
import { useRunsStore } from '../stores/runs'
import { useToastsStore } from '../stores/toasts'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import POwn from '../ui/POwn.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PStatus from '../ui/PStatus.vue'
import PVirtualList from '../ui/PVirtualList.vue'
import { formatDuration, formatTokens, formatWhen } from '../ui/status'
import { runWords, stopReasonText } from './display'

const runs = useRunsStore()
const apps = useAppsStore()
const toasts = useToastsStore()
const router = useRouter()
const filters = reactive({ app: runs.filters.app ?? '', status: runs.filters.status ?? '' })
const STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: 'awaiting_human', label: 'Waiting for you' },
  { value: 'running', label: 'Running' },
  { value: 'paused', label: 'Paused by you' },
  { value: 'queued', label: 'Queued' },
  { value: 'created', label: 'Created' },
  { value: 'completed', label: 'Completed' },
  { value: 'failed', label: 'Stopped' },
  { value: 'cancelled', label: 'Cancelled' },
]
const filtered = computed(() => !!(filters.app || filters.status))

function completedDetail(reason: string | null): string {
  if (!reason) return ''
  return stopReasonText(reason).replace(/^Completed\.\s*/, '').trim()
}

function apply(): void {
  void runs.load({ app: filters.app || undefined, status: filters.status || undefined })
  void runs.loadWaiting()
}

function showWaiting(): void {
  filters.status = 'awaiting_human'
  filters.app = ''
  apply()
}

const waitingCount = computed(() => `${runs.waiting.length}${runs.waitingMore ? '+' : ''}`)

async function resume(runId: string): Promise<void> {
  const store = useRunStore(runId)
  await store.control('resume')
  if (store.actionError) toasts.push(store.actionError.message, 'bad')
  else {
    toasts.push('Resumed run', 'ok')
    apply()
  }
}

const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null)

onMounted(() => {
  apply()
  if (apps.status === 'idle') void apps.load()
})
</script>

<template>
  <PPage title="Runs">
    <template #meta>Every deliberation on this server, from any application.</template>
    <template v-if="runs.waiting.length && filters.status !== 'awaiting_human'" #primary>
      <PButton variant="primary" @click="showWaiting">Show waiting runs ({{ waitingCount }})</PButton>
    </template>

    <div class="filters">
      <select v-model="filters.app" class="pn-input" aria-label="Application" @change="apply">
        <option value="">All applications</option>
        <option v-for="a in apps.all" :key="a.name" :value="a.name">{{ a.label }}</option>
      </select>
      <select v-model="filters.status" class="pn-input" aria-label="Status" @change="apply">
        <option value="">Any state</option>
        <option v-for="s in STATUS_OPTIONS" :key="s.value" :value="s.value">{{ s.label }}</option>
      </select>
    </div>

    <POwn v-if="runs.waiting.length && filters.status !== 'awaiting_human'" by="you" label="Waiting for you" class="waiting" role="status">
      <p class="pn-muted">
        <b class="pn-num">{{ waitingCount }}</b>
        {{ runs.waiting.length === 1 && !runs.waitingMore ? 'run is' : 'runs are' }} waiting for your answer before the panel continues.
      </p>
    </POwn>

    <PEmpty v-if="runs.status === 'error'" title="Could not load runs" tone="bad">
      {{ runs.error?.message }}
      <template #actions><PButton size="sm" variant="primary" @click="apply">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="runs.status === 'loading' && !runs.items.length" :lines="6" />
    <PEmpty v-else-if="!runs.items.length" :title="filtered ? 'No runs match these filters' : 'No runs yet'">
      <template v-if="!filtered">Runs appear here once an application starts a deliberation.</template>
    </PEmpty>
    <PVirtualList
      v-else
      :items="runs.items"
      mode="table"
      table-class="pn-table pn-table--stack"
      :colspan="7"
      :estimate-size="60"
      :key-of="(r) => r.runId"
    >
      <template #head>
        <tr>
          <th scope="col">Run</th>
          <th scope="col">Application</th>
          <th scope="col">State</th>
          <th scope="col" class="r">Tokens</th>
          <th scope="col" class="r">Duration</th>
          <th scope="col" class="r">Started</th>
          <th scope="col" class="r"><span class="pn-sr-only">Action</span></th>
        </tr>
      </template>
      <template #default="{ item: r }">
        <tr
          :class="['is-link', { wait: r.status === 'awaiting_human' }]"
          @click="router.push({ name: 'run', params: { runId: r.runId } })"
        >
          <td data-label="Run" class="pn-cell-bare">
            <div class="t">
              <RouterLink :to="{ name: 'run', params: { runId: r.runId } }" @click.stop>{{ r.title || r.runId }}</RouterLink>
              <span class="pn-mono pn-faint id">{{ r.runId }}</span>
            </div>
          </td>
          <td data-label="Application" class="pn-cell-meta">{{ apps.all.find((a) => a.name === r.app)?.label ?? r.app }}</td>
          <td data-label="State" class="pn-cell-bare">
            <PStatus :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" />
            <span v-if="runWords(r.status, r.error, r.stopReason).detail" class="pn-mono pn-faint reason">
              {{ runWords(r.status, r.error, r.stopReason).detail }}
            </span>
            <span v-if="r.status === 'completed' && completedDetail(r.stopReason)" class="pn-faint reason">
              {{ completedDetail(r.stopReason) }}
            </span>
          </td>
          <td data-label="Tokens" :class="['r pn-mono pn-num pn-cell-meta', { 'pn-cell-empty': !formatTokens(num(r.usage.total_tokens)) }]">{{ formatTokens(num(r.usage.total_tokens)) || '–' }}<span class="pn-stack-only"> tokens</span></td>
          <td data-label="Duration" :class="['r pn-mono pn-num pn-cell-meta', { 'pn-cell-empty': !formatDuration(num(r.usage.wall_seconds)) }]">{{ formatDuration(num(r.usage.wall_seconds)) || '–' }}</td>
          <td data-label="Started" class="r pn-faint pn-cell-meta">{{ formatWhen(r.createdAt) }}</td>
          <td class="r">
            <PButton v-if="r.status === 'paused'" size="sm" icon="play" @click.stop="resume(r.runId)">Resume run</PButton>
            <PButton
              v-else-if="r.status === 'awaiting_human'"
              size="sm"
              :to="{ name: 'run', params: { runId: r.runId } }"
              @click.stop
            >
              Answer turn
            </PButton>
          </td>
        </tr>
      </template>
    </PVirtualList>
    <PButton v-if="runs.nextCursor" class="more" :loading="runs.status === 'loading'" @click="runs.loadMore()">Load older runs</PButton>
  </PPage>
</template>

<style scoped>
.waiting {
  margin-bottom: var(--pn-space-4);
  padding-block: var(--pn-space-2);
}

.waiting p {
  font-size: var(--pn-text-sm);
}

.waiting b {
  color: var(--pn-text);
}

tr.wait td:first-child {
  box-shadow: inset var(--pn-rule-own) 0 0 var(--pn-own-you);
}

.filters {
  display: flex;
  gap: var(--pn-space-2);
  flex-wrap: wrap;
  margin-bottom: var(--pn-space-4);
}

.filters .pn-input {
  width: auto;
  min-width: 160px;
  min-height: 32px;
  padding-block: 0;
  font-size: var(--pn-text-sm);
}

.t {
  display: flex;
  flex-direction: column;
  max-width: 460px;
}

.t {
  gap: 2px;
}

.t a {
  color: var(--pn-text);
  font-weight: 550;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.id {
  font-size: var(--pn-text-xs);
}

.reason {
  display: block;
  margin-top: 2px;
  font-size: var(--pn-text-xs);
  max-width: 320px;
}

.r {
  text-align: right;
  white-space: nowrap;
}

.pn-mono {
  font-size: var(--pn-text-xs);
}

.more {
  margin-top: var(--pn-space-4);
}

@media (max-width: 600px) {
  .filters .pn-input {
    width: 100%;
  }

  .t,
  .reason {
    max-width: none;
  }

  .r {
    text-align: left;
    white-space: normal;
  }
}
</style>
