<script setup lang="ts">
// The decision forecast: the headline decision as the panel's pencil slip,
// then every criterion by panelist. In edit mode a person can override a
// decided value; the override becomes a protected field (rule 9).
import { computed } from 'vue'
import DecisionGrid from '../../../kernel/record/DecisionGrid.vue'
import type { GridRow } from '../../../kernel/record/grid'
import { besideCell, fullLabel, labelBody, shortLabel } from '../../../kernel/record/label'
import PProvenance from '../../../kernel/ui/PProvenance.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'

const props = defineProps<{ rows: readonly GridRow[]; participants: readonly string[]; editing: boolean; drafts: Readonly<Record<string, unknown>> }>()
const emit = defineEmits<{ draft: [path: string, value: unknown] }>()

const head = computed(() => props.rows[0] ?? null)
const headLabel = computed(() => {
  const r = head.value
  const v = r?.decision?.value
  if (!r || v === null || v === undefined) return 'Undecided'
  if (r.decision?.label) return fullLabel(r.decision.label)
  if (typeof v === 'number' && r.labels.length) return fullLabel(r.labels[Math.round(v - r.min)] ?? String(v))
  if (typeof v === 'boolean') return v ? 'Yes' : 'No'
  return String(v)
})
const headShort = computed(() => besideCell(shortLabel(headLabel.value), head.value?.decision?.value))
const headBody = computed(() => labelBody(headLabel.value))
/** The lowest and highest score, and the gap as a share of the scale; a yes/no split is the full scale. */
function range(r: GridRow): { lo: string; hi: string; width: number } | null {
  const all = Object.values(r.values)
  const flags = new Set(all.filter((x): x is boolean => typeof x === 'boolean'))
  if (flags.size > 1) return { lo: 'No', hi: 'Yes', width: 1 }
  const v = all.filter((x): x is number => typeof x === 'number')
  if (!v.length) return null
  const lo = Math.min(...v)
  const hi = Math.max(...v)
  return { lo: String(lo), hi: String(hi), width: (hi - lo) / Math.max(1, r.max - r.min) }
}
const agreement = computed(() => {
  const open = props.rows.filter((r) => r.contested)
  // Counted as scores, so it never reads as the room's list of open cruxes.
  if (!open.length) return 'No score stays split.'
  const n = open.length
  const lead = `${n} ${n === 1 ? 'score stays' : 'scores stay'} split`
  const ranged = open.map((r) => ({ r, s: range(r) })).filter((x) => x.s !== null)
  const widest = ranged.sort((a, b) => b.s!.width - a.s!.width)[0]
  return widest ? `${lead}; the widest is ${widest.r.title.toLowerCase()}, scored ${widest.s!.lo} to ${widest.s!.hi}.` : `${lead}.`
})

function draftOf(row: GridRow): string {
  const path = `decisions.${row.criterionId}.value`
  const v = path in props.drafts ? props.drafts[path] : row.decision?.value
  return v === null || v === undefined ? '' : String(v)
}

function onInput(row: GridRow, e: Event): void {
  const text = (e.target as HTMLInputElement).value.trim()
  const n = Number(text)
  emit('draft', `decisions.${row.criterionId}.value`, text === '' ? null : Number.isFinite(n) ? n : text)
}
</script>

<template>
  <section v-if="rows.length" id="rep-decision" class="decisions" aria-labelledby="dec-h">
    <h2 id="dec-h">Decision forecast</h2>
    <div v-if="head" class="forecast pn-pencil">
      <PProvenance who="The panel" :cost="`${head.decision?.method || 'no method recorded'} of ${participants.length} seats`" />
      <div class="big">
        <PScoreCell :value="head.decision?.value ?? null" :min="head.min" :max="head.max" />
        <p :class="['verdict', { long: headShort.length > 40 }]" :title="headLabel">{{ headShort }}</p>
      </div>
      <p v-if="headBody" class="full">{{ headBody }}</p>
      <p class="sum">
        {{ head.title }}<template v-if="typeof head.decision?.value === 'number'">, {{ head.decision.value }} of {{ head.max }}</template>.
        {{ agreement }} A forecast, not a decision: a person decides.
      </p>
    </div>
    <div class="table">
      <DecisionGrid :rows="rows" :participants="participants">
        <template v-if="editing" #decision="{ row }">
          <input
            class="pn-input edit"
            :value="draftOf(row)"
            inputmode="decimal"
            :aria-label="`Decision on ${row.title}`"
            @input="onInput(row, $event)"
          />
        </template>
      </DecisionGrid>
    </div>
    <p class="note">Scores and decisions are copied from the ledger. The report writer does not produce numbers.</p>
  </section>
</template>

<style scoped>
.decisions {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  scroll-margin-top: var(--pn-space-4);
}

h2 {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-xl);
  font-weight: 500;
  letter-spacing: -0.01em;
  line-height: 1.2;
}

/* The forecast is the panel's: tracing paper with a hatched edge, never ink. */
.forecast {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-block: var(--pn-space-4);
  padding-right: var(--pn-space-4);
}

.big {
  display: flex;
  align-items: center;
  gap: 14px;
  margin: 2px 0;
}

.big :deep(.pn-score) {
  min-width: 48px;
  min-height: 40px;
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.verdict {
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-2xl);
  font-weight: 600;
  line-height: 1.05;
  letter-spacing: -0.02em;
  color: var(--pn-text);
}

/* A label with no short head reads as a sentence, not a headline. */
.verdict.long {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-lg);
  font-weight: 500;
  line-height: 1.35;
  letter-spacing: 0;
}

/* The venue's wording of the scale point: the form's words, not the paper's. */
.full {
  max-width: 64ch;
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-read);
  line-height: 1.5;
}

.sum {
  max-width: 72ch;
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  color: var(--pn-text-muted);
}

.table {
  border-block: 1px solid var(--pn-border);
}

.edit {
  width: 80px;
  min-height: 28px;
  padding: 2px 6px;
}

.note {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}
</style>
