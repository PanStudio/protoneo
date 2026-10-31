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
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PStatus from '../ui/PStatus.vue'
import { formatDuration, formatTokens, formatWhen, statusLabel } from '../ui/status'
import { stopReasonText } from './display'

const runs = useRunsStore()
const apps = useAppsStore()
const toasts = useToastsStore()
const router = useRouter()
const filters = reactive({ app: runs.filters.app ?? '', status: runs.filters.status ?? '' })
const STATUSES = ['created', 'queued', 'running', 'paused', 'awaiting_human', 'completed', 'failed', 'cancelled']
const filtered = computed(() => !!(filters.app || filters.status))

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
    toasts.push('Run resumed', 'ok')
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
    <div class="filters">
      <select v-model="filters.app" class="pn-input" aria-label="Application" @change="apply">
        <option value="">All applications</option>
        <option v-for="a in apps.all" :key="a.name" :value="a.name">{{ a.label }}</option>
      </select>
      <select v-model="filters.status" class="pn-input" aria-label="Status" @change="apply">
        <option value="">Any status</option>
        <option v-for="s in STATUSES" :key="s" :value="s">{{ statusLabel(s) }}</option>
      </select>
    </div>

    <div v-if="runs.waiting.length && filters.status !== 'awaiting_human'" class="waiting" role="status">
      <span class="dot" aria-hidden="true" />
      <span>
        <b>{{ waitingCount }} {{ runs.waiting.length === 1 && !runs.waitingMore ? 'run is' : 'runs are' }} waiting for a human answer.</b>
        The deliberation continues once the waiting turn is answered.
      </span>
      <PButton size="sm" @click="showWaiting">Show them</PButton>
    </div>

    <PEmpty v-if="runs.status === 'error'" title="Could not load runs" tone="bad" icon="alert">
      {{ runs.error?.message }}
      <template #actions><PButton size="sm" @click="apply">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="runs.status === 'loading' && !runs.items.length" :lines="6" />
    <PEmpty v-else-if="!runs.items.length" :title="filtered ? 'No runs match these filters' : 'No runs yet'" icon="runs">
      <template v-if="!filtered">Runs appear here when an application starts a deliberation.</template>
    </PEmpty>
    <div v-else class="pn-scroll-x">
      <table class="pn-table">
        <thead>
          <tr><th>Run</th><th>App</th><th>State</th><th class="r">Tokens</th><th class="r">Time</th><th class="r">Started</th><th /></tr>
        </thead>
        <tbody>
          <tr v-for="r in runs.items" :key="r.runId" :class="['is-link', { wait: r.status === 'awaiting_human' }]" @click="router.push({ name: 'run', params: { runId: r.runId } })">
            <td class="t">
              <RouterLink :to="{ name: 'run', params: { runId: r.runId } }" @click.stop>{{ r.title || r.runId }}</RouterLink>
              <span class="pn-mono pn-faint id">{{ r.runId }}</span>
            </td>
            <td>{{ r.app }}</td>
            <td>
              <PStatus :status="r.status" />
              <span v-if="r.stopReason" class="pn-faint reason">{{ stopReasonText(r.stopReason) }}</span>
            </td>
            <td class="r pn-mono">{{ formatTokens(num(r.usage.total_tokens)) }}</td>
            <td class="r pn-mono">{{ formatDuration(num(r.usage.wall_seconds)) }}</td>
            <td class="r pn-faint">{{ formatWhen(r.createdAt) }}</td>
            <td class="r">
              <PButton v-if="r.status === 'paused'" size="sm" icon="play" @click.stop="resume(r.runId)">Resume</PButton>
              <PButton v-else-if="r.status === 'awaiting_human'" size="sm" variant="primary" :to="{ name: 'run', params: { runId: r.runId } }" @click.stop>Answer</PButton>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <PButton v-if="runs.nextCursor" class="more" :loading="runs.status === 'loading'" @click="runs.loadMore()">Load more</PButton>
  </PPage>
</template>

<style scoped>
.waiting {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin-bottom: 16px;
  padding: 10px 14px;
  border: 1px solid var(--pn-warn);
  border-left-width: 3px;
  background: var(--pn-warn-soft);
  font-size: 13px;
}

.waiting > span:nth-child(2) {
  flex: 1 1 260px;
}

.waiting .dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--pn-warn);
}

tr.wait td:first-child {
  box-shadow: inset 3px 0 0 var(--pn-warn);
}

.filters {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.filters .pn-input {
  width: auto;
  min-width: 180px;
}

.t {
  display: flex;
  flex-direction: column;
  max-width: 460px;
}

.t a {
  color: var(--pn-text);
  font-weight: 500;
}

.id {
  font-size: var(--pn-text-xs);
}

.reason {
  display: block;
  font-size: var(--pn-text-xs);
  max-width: 320px;
}

.r {
  text-align: right;
  white-space: nowrap;
}

.more {
  margin-top: 16px;
}
</style>
