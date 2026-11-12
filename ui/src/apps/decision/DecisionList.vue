<script setup lang="ts">
// Decision runs on this server, newest first, and the programs a new one can use.
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import type { RunInfo } from '../../kernel/run/adapters'
import { stopReasonText } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatWhen } from '../../kernel/ui/status'
import { optionLabels } from './api'
import { useDecisionStore } from './store'

const store = useDecisionStore()
const router = useRouter()
onMounted(() => void store.load())

function options(meta: Record<string, unknown>): string {
  return Object.keys(optionLabels(meta)).join(' · ')
}

function peopleStatus(r: RunInfo): string | undefined {
  if (r.status === 'awaiting_human') return 'Waiting for you'
  if (r.status === 'paused') return 'Paused by you'
  if (r.status === 'failed') {
    const why = r.error || (r.stopReason ? stopReasonText(r.stopReason) : '') || 'failed'
    return `Stopped: ${why.replace(/\.$/, '')}`
  }
  if (r.status === 'cancelled') return 'Stopped: cancelled by you'
  return undefined
}
</script>

<template>
  <PPage title="Decisions">
    <template #meta>A panel weighs a decision record: which option its evidence favors, and whether it supports the choice made.</template>
    <template v-if="store.runs.length" #primary>
      <PButton variant="primary" icon="plus" to="/decision/new">Start a decision</PButton>
    </template>

    <PEmpty v-if="store.status === 'error'" title="Could not load decisions" tone="bad">
      {{ store.error?.message }}
      <template #actions><PButton size="sm" variant="primary" @click="store.load()">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="store.status !== 'ready' && !store.runs.length" :lines="5" />
    <PEmpty v-else-if="!store.runs.length" title="No decisions yet">
      Upload a decision record, list its options and start a panel.
      <template #actions><PButton variant="primary" icon="plus" to="/decision/new">Start a decision</PButton></template>
    </PEmpty>
    <table v-else class="pn-table pn-table--stack">
      <thead>
        <tr>
          <th scope="col">Record</th>
          <th scope="col">Options</th>
          <th scope="col">State</th>
          <th scope="col" class="r">Started</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in store.runs" :key="r.runId" class="is-link" @click="router.push(`/decision/runs/${r.runId}`)">
          <td data-label="Record">
            <div class="t">
              <RouterLink :to="`/decision/runs/${r.runId}`" @click.stop>{{ r.title || r.runId }}</RouterLink>
              <span class="pn-mono pn-faint id">{{ r.runId }}</span>
            </div>
          </td>
          <td data-label="Options" class="pn-mono">{{ options(r.meta) || '–' }}</td>
          <td data-label="State">
            <PStatus :status="r.status" :label="peopleStatus(r)" />
            <span
              v-if="r.status === 'completed' && r.stopReason && stopReasonText(r.stopReason) !== 'Completed.'"
              class="pn-faint reason"
            >
              {{ stopReasonText(r.stopReason).replace(/^Completed\.\s*/, '') }}
            </span>
          </td>
          <td data-label="Started" class="r pn-faint">{{ formatWhen(r.createdAt) }}</td>
        </tr>
      </tbody>
    </table>

    <section v-if="store.programs.length" class="programs" aria-labelledby="dp-h">
      <div class="pn-section-rule">
        <h2 id="dp-h">Programs</h2>
      </div>
      <POwn v-for="p in store.programs" :key="p.programId" by="panel" :label="p.name" :meta="p.programId" class="prog">
        <p class="pn-muted">{{ p.description }}</p>
        <p class="pn-faint seats pn-num">
          {{ p.assessors.map((a) => a.displayRole).join(', ') }}, one advocate per option, {{ p.adjudicator?.displayRole ?? 'a judge' }} ·
          {{ p.rounds }} {{ p.rounds === 1 ? 'round' : 'rounds' }} of argument
        </p>
      </POwn>
    </section>
  </PPage>
</template>

<style scoped>
.t {
  display: flex;
  flex-direction: column;
  max-width: 460px;
}

.t a {
  color: var(--pn-text);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.id,
.reason,
.pn-mono {
  font-size: var(--pn-text-xs);
}

.reason {
  display: block;
  max-width: 320px;
}

.r {
  text-align: right;
  white-space: nowrap;
}

.programs {
  margin-top: var(--pn-space-6);
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.programs h2 {
  font-size: var(--pn-text-lg);
}

.prog {
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-3) calc(var(--pn-rule-own) + var(--pn-space-3));
  border: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

.prog p {
  font-size: var(--pn-text-sm);
}

@media (max-width: 600px) {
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
