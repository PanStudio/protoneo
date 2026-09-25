<script setup lang="ts">
// All runs on this server, newest first as the server returns them.
import './run.css'
import { onMounted, reactive } from 'vue'
import { useRunsStore } from '../stores/runs'
import { formatTime, statusLabel, statusTone } from './display'

const runs = useRunsStore()
const filters = reactive({ app: runs.filters.app ?? '', status: runs.filters.status ?? '' })
const STATUSES = ['created', 'queued', 'running', 'paused', 'awaiting_human', 'completed', 'failed', 'cancelled']

function apply(): void {
  void runs.load({ app: filters.app.trim() || undefined, status: filters.status || undefined })
}

onMounted(apply)
</script>

<template>
  <div class="runs">
    <header class="head">
      <h1>Runs</h1>
      <form class="filters" @submit.prevent="apply">
        <input v-model="filters.app" class="pn-input" type="search" placeholder="Application" aria-label="Application" />
        <select v-model="filters.status" class="pn-input" aria-label="Status" @change="apply">
          <option value="">Any status</option>
          <option v-for="s in STATUSES" :key="s" :value="s">{{ statusLabel(s) }}</option>
        </select>
        <button type="submit" class="pn-btn">Filter</button>
      </form>
    </header>

    <p v-if="runs.status === 'error'" class="pn-error">
      Could not load runs: {{ runs.error?.message }}
      <button type="button" class="pn-btn" @click="apply">Retry</button>
    </p>
    <p v-else-if="runs.status === 'ready' && runs.items.length === 0" class="pn-muted">No runs match.</p>

    <table v-if="runs.items.length > 0">
      <thead>
        <tr>
          <th scope="col">Run</th>
          <th scope="col">Application</th>
          <th scope="col">Status</th>
          <th scope="col">Created</th>
          <th scope="col">Finished</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="run in runs.items" :key="run.runId">
          <td>
            <RouterLink :to="{ name: 'run', params: { runId: run.runId } }" class="mono">{{ run.runId }}</RouterLink>
          </td>
          <td>{{ run.app }}</td>
          <td>
            <span class="pn-badge" :data-tone="statusTone(run.status)">{{ statusLabel(run.status) }}</span>
            <span v-if="run.stopReason" class="reason">{{ run.stopReason }}</span>
          </td>
          <td>{{ formatTime(run.createdAt) }}</td>
          <td>{{ formatTime(run.finishedAt) }}</td>
        </tr>
      </tbody>
    </table>

    <p v-if="runs.status === 'loading'" class="pn-muted">Loading runs.</p>
    <button v-else-if="runs.nextCursor" type="button" class="pn-btn more" @click="runs.loadMore()">Load more</button>
  </div>
</template>

<style scoped>
.runs {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3);
}

h1 {
  font-size: 20px;
}

.filters {
  display: flex;
  gap: var(--pn-space-2);
}

table {
  width: 100%;
  border-collapse: collapse;
  background: var(--pn-surface);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
  font-size: 13px;
}

th,
td {
  text-align: left;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
}

th {
  font-weight: 600;
  color: var(--pn-text-muted);
}

.mono {
  font-family: var(--pn-font-mono);
}

.reason {
  margin-left: var(--pn-space-2);
  color: var(--pn-text-muted);
}

.more {
  align-self: center;
}
</style>
