<script setup lang="ts">
// Decision runs on this server, newest first, and the programs a new one can use.
import { onMounted } from 'vue'
import { stopReasonText } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatWhen } from '../../kernel/ui/status'
import { optionLabels } from './api'
import { useDecisionStore } from './store'

const store = useDecisionStore()
onMounted(() => void store.load())

function options(meta: Record<string, unknown>): string {
  return Object.keys(optionLabels(meta)).join(' · ')
}
</script>

<template>
  <PPage title="Decisions">
    <template #meta>A panel weighs a decision record: which option its evidence favors, and whether it supports the choice it made.</template>
    <template #actions><PButton variant="primary" icon="plus" to="/decision/new">New decision</PButton></template>

    <PEmpty v-if="store.status === 'error'" title="Could not load decisions" tone="bad" icon="alert">
      {{ store.error?.message }}
      <template #actions><PButton size="sm" @click="store.load()">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="store.status !== 'ready' && !store.runs.length" :lines="5" />
    <PEmpty v-else-if="!store.runs.length" title="No decisions yet" icon="scale">
      Upload a decision record, list its options and start a panel.
      <template #actions><PButton size="sm" variant="primary" to="/decision/new">New decision</PButton></template>
    </PEmpty>
    <div v-else class="pn-scroll-x">
      <table class="pn-table">
        <thead>
          <tr><th>Record</th><th>Options</th><th>State</th><th class="r">Started</th></tr>
        </thead>
        <tbody>
          <tr v-for="r in store.runs" :key="r.runId">
            <td class="t">
              <RouterLink :to="`/decision/runs/${r.runId}`">{{ r.title || r.runId }}</RouterLink>
              <span class="pn-mono pn-faint id">{{ r.runId }}</span>
            </td>
            <td class="pn-mono">{{ options(r.meta) }}</td>
            <td>
              <PStatus :status="r.status" />
              <span v-if="r.stopReason && r.status !== 'completed'" class="pn-faint reason">{{ stopReasonText(r.stopReason) }}</span>
            </td>
            <td class="r pn-faint">{{ formatWhen(r.createdAt) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <section v-if="store.programs.length" class="programs" aria-labelledby="dp-h">
      <h2 id="dp-h">Programs</h2>
      <article v-for="p in store.programs" :key="p.programId" class="prog">
        <h3>{{ p.name }} <span class="pn-mono pn-faint">{{ p.programId }}</span></h3>
        <p class="pn-muted">{{ p.description }}</p>
        <p class="pn-faint seats">
          {{ p.assessors.map((a) => a.displayRole).join(', ') }}, one advocate per option, {{ p.adjudicator?.displayRole ?? 'a judge' }} ·
          {{ p.rounds }} {{ p.rounds === 1 ? 'round' : 'rounds' }} of argument
        </p>
      </article>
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
}

.id,
.reason {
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
  margin-top: 32px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.programs h2 {
  font-size: var(--pn-text-xs);
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--pn-text-faint);
}

.prog {
  padding: 14px 16px;
  border: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

.prog h3 {
  font-size: 15px;
  display: flex;
  gap: 8px;
  align-items: baseline;
  flex-wrap: wrap;
}

.prog p {
  margin: 4px 0 0;
  font-size: 13px;
}
</style>
