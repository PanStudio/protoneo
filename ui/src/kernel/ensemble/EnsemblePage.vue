<script setup lang="ts">
// One ensemble: k panels over the same sources. Every panel's decision on
// every criterion stays visible next to the median, the spread and the
// agreement statistics, so a split is read as data and never averaged away.
import '../run/run.css'
import { computed, onBeforeUnmount, shallowRef, watch } from 'vue'
import { formatValue } from '../run/adapters'
import { runWords } from '../run/display'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PScoreCell from '../ui/PScoreCell.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PStatus from '../ui/PStatus.vue'
import { formatTokens } from '../ui/status'
import { flagView, LOW_AGREEMENT } from './model'
import { useEnsembleStore } from './store'

const props = defineProps<{ ensembleId: string }>()

const s = shallowRef(useEnsembleStore(props.ensembleId))
s.value.attach()
watch(
  () => props.ensembleId,
  (next) => {
    s.value.detach()
    s.value = useEnsembleStore(next)
    s.value.attach()
  },
)
onBeforeUnmount(() => s.value.detach())

const e = computed(() => s.value.ensemble)
const runIds = computed(() => e.value?.runIds ?? [])
const byCriterion = computed(() => Object.fromEntries(s.value.criteria.map((c) => [c.criterionId, c])))
const titles = computed(() => Object.fromEntries(s.value.criteria.map((c) => [c.criterionId, c.title])))
const flags = computed(() =>
  (e.value?.flags ?? []).map((f) =>
    flagView(f, runIds.value, titles.value, (cid) => e.value?.aggregates.find((a) => a.criterionId === cid)?.agreement ?? null),
  ),
)
const failed = computed(() => new Set(flags.value.map((f) => f.runId).filter((x): x is string => !!x)))
const split = computed(() => new Set(flags.value.map((f) => f.criterionId).filter((x): x is string => !!x)))
const title = computed(() => s.value.runs[runIds.value[0] ?? '']?.title.replace(/^Ensemble:\s*/, '') ?? '')

function scaleOf(cid: string): { min: number; max: number } {
  const scale = byCriterion.value[cid]?.scale
  return { min: scale?.min ?? 1, max: scale?.max ?? 5 }
}

function cell(value: unknown): number | string | boolean | null {
  if (value === null || value === undefined) return null
  return typeof value === 'number' || typeof value === 'string' || typeof value === 'boolean' ? value : formatValue(value)
}

function stat(n: number | null, digits = 2): string {
  return n === null ? '–' : n.toFixed(digits)
}

const tokens = (runId: string) => {
  const t = s.value.runs[runId]?.usage.total_tokens
  return typeof t === 'number' ? formatTokens(t) : ''
}
</script>

<template>
  <PPage :crumbs="[{ label: 'Runs', to: '/runs' }]" :title="title ? `Ensemble: ${title}` : 'Ensemble'" wide>
    <template #meta>
      <span class="pn-mono pn-faint">{{ ensembleId }}</span>
      <PStatus v-if="e" :status="e.status" />
      <span v-if="e">{{ runIds.length }} panels over the same sources</span>
      <span v-if="e && !s.settled" class="pn-faint">Updating as panels finish</span>
    </template>

    <PEmpty v-if="s.status === 'error'" title="Could not load the ensemble" tone="bad" icon="alert">{{ s.error?.message }}</PEmpty>
    <PSkeleton v-else-if="!e" :lines="8" />
    <div v-else class="ens">
      <ul v-if="flags.length" class="flags" aria-label="Flags">
        <li v-for="(f, i) in flags" :key="i" :data-tone="f.tone">
          <span v-if="f.tone === 'signal'" class="diamond" aria-hidden="true" />
          <span><b>{{ f.tone === 'bad' ? 'Failed panel' : f.tone === 'signal' ? 'Disagreement' : 'Note' }}</b> {{ f.text }}</span>
        </li>
      </ul>

      <section class="pn-panel" aria-labelledby="ens-crit">
        <h2 id="ens-crit">Decisions by criterion</h2>
        <p class="pn-muted note">
          One column per panel. On a numeric scale, agreement is 1 minus the IQR as a share of the scale; on other scales it is the share of panels
          that chose the most common value. Below {{ LOW_AGREEMENT }} the criterion is flagged. Alpha is Krippendorff's alpha over seats and panels:
          1 is full agreement, 0 is what chance gives, below 0 is systematic disagreement.
        </p>
        <PEmpty v-if="!e.aggregates.length" title="No decisions yet" icon="runs">The aggregates appear when the panels have decided.</PEmpty>
        <div v-else class="pn-scroll-x">
          <table class="pn-table grid">
            <thead>
              <tr>
                <th scope="col">Criterion</th>
                <th v-for="(id, i) in runIds" :key="id" scope="col" class="c" :class="{ off: failed.has(id) }">P{{ i + 1 }}</th>
                <th scope="col" class="c">Median</th>
                <th scope="col" class="r">IQR</th>
                <th scope="col" class="r">Agreement</th>
                <th scope="col" class="r">Alpha</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="a in e.aggregates" :key="a.criterionId" :class="{ split: split.has(a.criterionId) }">
                <td class="crit">{{ titles[a.criterionId] ?? a.criterionId }}</td>
                <td v-for="(id, i) in runIds" :key="id" class="c">
                  <span v-if="failed.has(id)" class="fail" :title="`Panel ${i + 1} failed`">failed</span>
                  <PScoreCell v-else :value="cell(a.values[i])" v-bind="scaleOf(a.criterionId)" size="sm" :title="`Panel ${i + 1}`" />
                </td>
                <td class="c"><PScoreCell :value="cell(a.median)" v-bind="scaleOf(a.criterionId)" size="sm" title="Median" /></td>
                <td class="r pn-mono">{{ stat(a.iqr, 1) }}</td>
                <td class="r pn-mono" :class="{ low: a.agreement !== null && a.agreement < LOW_AGREEMENT }">{{ stat(a.agreement) }}</td>
                <td class="r pn-mono" :title="a.alpha === null ? 'Alpha needs at least three panels with decisions' : undefined">{{ stat(a.alpha) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="pn-panel" aria-labelledby="ens-runs">
        <h2 id="ens-runs">Panels</h2>
        <ol class="runs">
          <li v-for="(id, i) in runIds" :key="id" :class="{ off: failed.has(id) }">
            <span class="n pn-mono">P{{ i + 1 }}</span>
            <RouterLink :to="{ name: 'run', params: { runId: id } }" class="pn-mono">{{ id }}</RouterLink>
            <PStatus :status="s.runs[id]?.status" :label="runWords(s.runs[id]?.status, s.runs[id]?.error, s.runs[id]?.stopReason).label" />
            <span v-if="runWords(s.runs[id]?.status, s.runs[id]?.error).detail" class="pn-faint pn-mono">{{ runWords(s.runs[id]?.status, s.runs[id]?.error).detail }}</span>
            <span v-if="tokens(id)" class="pn-faint pn-mono pn-num">{{ tokens(id) }} tokens</span>
          </li>
        </ol>
      </section>
    </div>
  </PPage>
</template>

<style scoped>
.ens {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.flags {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* A flag is a card; disagreement carries the crux edge and diamond, with its words in ink. */
.flags li {
  position: relative;
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 10px 14px 10px calc(14px + 3px);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  overflow: hidden;
}

.flags li::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: var(--pn-border-strong);
}

.flags li[data-tone='signal']::before {
  background: var(--pn-signal);
}

.flags li[data-tone='bad'] {
  background: var(--pn-danger-soft);
}

.flags li[data-tone='bad']::before {
  background: var(--pn-danger);
}

.flags b {
  font-weight: 600;
}

.diamond {
  flex: none;
  width: 8px;
  height: 8px;
  rotate: 45deg;
  background: var(--pn-signal);
}

.note {
  font-size: var(--pn-text-sm);
  max-width: 90ch;
}

.grid th,
.grid td {
  white-space: nowrap;
}

.crit {
  text-align: left;
  font-weight: 500;
  min-width: 160px;
  white-space: normal;
}

.c {
  text-align: center;
}

.r {
  text-align: right;
}

th.off {
  color: var(--pn-danger);
}

tr.split .crit {
  box-shadow: inset 3px 0 0 var(--pn-signal);
  padding-left: 12px;
}

/* Low agreement is marked by the diamond; the number stays in ink. */
.low {
  font-weight: 600;
}

.low::before {
  content: '';
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 6px;
  rotate: 45deg;
  background: var(--pn-signal);
}

.fail {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  min-height: 26px;
  padding: 0 4px;
  border: 1px dashed var(--pn-danger);
  border-radius: var(--pn-radius-sm);
  color: var(--pn-danger);
  font-size: var(--pn-text-xs);
}

.runs {
  list-style: none;
  margin: 0;
  padding: 0;
}

.runs li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  padding: 8px 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-xs);
}

.runs li.off .n {
  color: var(--pn-danger);
}

.n {
  font-weight: 600;
  min-width: 2.2em;
}

.err {
  flex-basis: 100%;
  font-size: var(--pn-text-xs);
}
</style>
