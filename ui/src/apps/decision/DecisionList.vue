<script setup lang="ts">
// Decision runs on this server, newest first, and the programs a new one can use.
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { runWords, seriesColor, stopReasonText } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatWhen } from '../../kernel/ui/status'
import { useDecisionStore } from './store'

const store = useDecisionStore()
const router = useRouter()
onMounted(() => void store.load())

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
          <th scope="col">State</th>
          <th scope="col" class="r">Started</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in store.runs" :key="r.runId" class="is-link" @click="router.push(`/decision/runs/${r.runId}`)">
          <td data-label="Record" class="pn-cell-bare">
            <div class="t">
              <RouterLink :to="`/decision/runs/${r.runId}`" @click.stop>{{ r.title || r.runId }}</RouterLink>
              <span class="pn-mono pn-faint id">{{ r.runId }}</span>
            </div>
          </td>
          <td data-label="State" class="pn-cell-bare">
            <PStatus :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" />
            <span v-if="runWords(r.status, r.error, r.stopReason).detail" class="pn-mono pn-faint reason">
              {{ runWords(r.status, r.error, r.stopReason).detail }}
            </span>
            <span
              v-if="r.status === 'completed' && r.stopReason && stopReasonText(r.stopReason) !== 'Completed.'"
              class="pn-faint reason"
            >
              {{ stopReasonText(r.stopReason).replace(/^Completed\.\s*/, '') }}
            </span>
          </td>
          <td data-label="Started" class="r pn-faint pn-cell-meta">{{ formatWhen(r.createdAt) }}</td>
        </tr>
      </tbody>
    </table>

    <section v-if="store.programs.length" class="programs" aria-labelledby="dp-h">
      <div class="pn-section-head">
        <div>
          <h2 id="dp-h">Programs</h2>
          <p>How a decision panel is seated and how long it argues.</p>
        </div>
      </div>
      <article v-for="p in store.programs" :key="p.programId" class="prog pn-card">
        <div class="about">
          <h3>{{ p.name }} <span class="pn-mono pn-faint">{{ p.programId }}</span></h3>
          <p class="pn-muted">{{ p.description }}</p>
        </div>
        <dl class="facts">
          <div>
            <dt>Assessors</dt>
            <dd>
              <span v-for="(a, i) in p.assessors" :key="a.roleId" class="pn-who" :style="{ '--who': seriesColor(i) }">{{ a.displayRole }}</span>
            </dd>
          </div>
          <div>
            <dt>Advocates</dt>
            <dd>One for each option</dd>
          </div>
          <div>
            <dt>Decides</dt>
            <dd>{{ p.adjudicator?.displayRole ?? 'A judge' }}, after {{ p.rounds }} {{ p.rounds === 1 ? 'round' : 'rounds' }} of argument</dd>
          </div>
        </dl>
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
  overflow-wrap: anywhere;
}

.id,
.reason,
.pn-mono {
  font-size: var(--pn-text-xs);
}

.reason {
  display: block;
  margin-top: 2px;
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

.prog {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-4) var(--pn-space-5);
}

.prog h3 {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-md);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.about p {
  margin-top: 2px;
  font-size: var(--pn-text-sm);
}

.facts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3) var(--pn-space-6);
  margin: 0;
  padding-top: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.facts dt {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.facts dd {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 14px;
  margin: 2px 0 0;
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
