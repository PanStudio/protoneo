<script setup lang="ts">
// The ranked cohort: one row per submission with its decisions, how far the
// panel ended apart, open disputes, evidence quality and flags. Clicking a
// criterion's header ranks by it.
import { fullLabel, shortLabel } from '../../../kernel/record/label'
import PBadge from '../../../kernel/ui/PBadge.vue'
import POwn from '../../../kernel/ui/POwn.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import { ITEM_STATUS, rowFlags, type CohortRow, type CriterionInfo } from './model'

const props = defineProps<{ rows: readonly CohortRow[]; criteria: readonly CriterionInfo[]; rankBy: string | null; jobOf: (itemKey: string) => string | null }>()
const emit = defineEmits<{ rank: [criterionId: string] }>()

const title = (id: string) => props.criteria.find((c) => c.criterionId === id)?.title ?? id

function widest(row: CohortRow): { value: number; criterion: string } | null {
  let best: { value: number; criterion: string } | null = null
  for (const [c, v] of Object.entries(row.spread)) if (v !== null && (!best || v > best.value)) best = { value: v, criterion: c }
  return best
}

function link(row: CohortRow) {
  const job = props.jobOf(row.itemKey)
  if (job) return { name: 'review-job', params: { jobId: job } }
  return row.runId ? { name: 'run', params: { runId: row.runId } } : null
}
</script>

<template>
  <div class="pn-scroll-x">
    <table class="pn-table pn-table--stack cohort">
      <thead>
        <tr>
          <th class="r">Rank</th>
          <th>Paper</th>
          <th v-for="c in criteria" :key="c.criterionId" class="crit" :aria-sort="rankBy === c.criterionId ? 'descending' : 'none'">
            <button type="button" :class="{ on: rankBy === c.criterionId }" :title="`Rank by ${c.title}`" @click="emit('rank', c.criterionId)">
              {{ c.title }}<span v-if="rankBy === c.criterionId" aria-hidden="true"> ▼</span>
            </button>
          </th>
          <th class="r">Spread</th>
          <th class="r">Open cruxes</th>
          <th class="r">Verified quotes</th>
          <th>Flags</th>
        </tr>
      </thead>
      <tbody>
        <template v-for="row in rows" :key="row.itemKey">
          <tr :class="{ failed: row.status !== 'completed' }">
            <td data-label="Rank" class="r pn-mono">{{ row.rank ?? '–' }}</td>
            <td data-label="Paper" class="sub">
              <RouterLink v-if="link(row)" :to="link(row)!">{{ row.title || row.itemKey }}</RouterLink>
              <span v-else>{{ row.title || row.itemKey }}</span>
              <span class="pn-mono pn-faint key">{{ row.itemKey }}</span>
            </td>
            <template v-if="row.status === 'completed'">
              <td v-for="c in criteria" :key="c.criterionId" :data-label="c.title" class="score">
                <POwn by="panel" label="Panel decision" inline><PScoreCell :value="row.decisions[c.criterionId]" :min="c.min" :max="c.max" size="sm" :title="fullLabel(row.labels[c.criterionId] ?? c.title)" /></POwn>
                <span v-if="row.labels[c.criterionId]" class="lbl" :title="fullLabel(row.labels[c.criterionId]!)">{{ shortLabel(row.labels[c.criterionId]!) }}</span>
              </td>
              <td data-label="Spread" class="r pn-mono" :title="widest(row) ? title(widest(row)!.criterion) : undefined">{{ widest(row)?.value.toFixed(1) ?? '–' }}</td>
              <td data-label="Open cruxes" :class="['r', 'pn-mono', { signal: row.openCruxes > 0 }]">{{ row.openCruxes }}</td>
              <td data-label="Verified quotes" class="r pn-mono">{{ row.citationRate === null ? '–' : `${Math.round(row.citationRate * 100)}%` }}</td>
              <td data-label="Flags">
                <span class="flags">
                  <span v-if="rowFlags(row.flags, row.compliance, title).split" class="split"><span class="crux-label">Crux</span> · {{ rowFlags(row.flags, row.compliance, title).split }}</span>
                  <PBadge v-for="f in rowFlags(row.flags, row.compliance, title).others" :key="f" tone="warn">{{ f }}</PBadge>
                </span>
              </td>
            </template>
            <td v-else data-label="State" :colspan="criteria.length + 4">
              <PStatus :status="row.status" :label="ITEM_STATUS[row.status] ?? row.status" />
              <span v-if="row.error" class="err">{{ row.error }}</span>
            </td>
          </tr>
        </template>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.cohort th {
  white-space: normal;
  vertical-align: bottom;
}

.crit button {
  border: 0;
  padding: 0;
  background: none;
  font: inherit;
  color: inherit;
  text-transform: inherit;
  letter-spacing: inherit;
  cursor: pointer;
  min-height: 32px;
  text-align: left;
  white-space: normal;
}

.crit button:hover,
.crit .on {
  color: var(--pn-text);
}

.crit .on {
  text-decoration: underline;
  text-underline-offset: 4px;
}

.sub {
  min-width: 220px;
}

.sub a {
  color: var(--pn-text);
  font-weight: 500;
}

.key {
  display: block;
  font-size: var(--pn-text-xs);
}

.score {
  white-space: nowrap;
}

.lbl {
  display: inline-block;
  max-width: 18ch;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: middle;
  margin-left: 6px;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.r {
  text-align: right;
  white-space: nowrap;
}

.signal {
  color: var(--pn-signal);
  font-weight: 600;
}

.split {
  flex-basis: 100%;
  font-weight: 600;
  font-size: var(--pn-text-sm);
  white-space: normal;
}
.crux-label { color: var(--pn-signal); }
.pn-mono { font-size: var(--pn-text-xs); }

.flags {
  min-width: 320px;
  display: inline-flex;
  flex-wrap: wrap;
  gap: 4px;
}

.err {
  margin-left: 10px;
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
@media (max-width: 600px) {
  .sub, .flags { min-width: 0; max-width: 100%; }
  .r, .score { text-align: left; white-space: normal; }
  .lbl { white-space: normal; max-width: 100%; }
}
</style>
