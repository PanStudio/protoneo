<script setup lang="ts">
// The decision forecast: the headline decision, then every criterion by
// panelist. In edit mode a person can override a decided value; the override
// becomes a protected field (rule 9).
import { computed } from 'vue'
import DecisionGrid from '../../../kernel/record/DecisionGrid.vue'
import type { GridRow } from '../../../kernel/record/grid'
import { fullLabel, shortLabel } from '../../../kernel/record/label'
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
const headShort = computed(() => shortLabel(headLabel.value))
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
  if (!open.length) return 'The panel left no dispute open.'
  const n = open.length
  const lead = `${n} ${n === 1 ? 'dispute stays' : 'disputes stay'} open`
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
  <section class="decisions" aria-labelledby="dec-h">
    <div v-if="head" class="headline">
      <span class="pn-label" id="dec-h">Decision forecast</span>
      <div class="big">
        <PScoreCell :value="head.decision?.value ?? null" :min="head.min" :max="head.max" />
        <h2 :class="{ long: headShort.length > 40 }" :title="headLabel">{{ headShort }}</h2>
      </div>
      <p v-if="headShort !== headLabel" class="full">{{ headLabel }}</p>
      <p class="pn-muted">
        {{ head.title }}<template v-if="typeof head.decision?.value === 'number'">, {{ head.decision.value }} of {{ head.max }}</template>,
        {{ head.decision?.method || 'no method recorded' }} of {{ participants.length }} panelists. {{ agreement }}
      </p>
    </div>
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
    <p class="pn-faint note">Scores and decisions are copied from the ledger. The report writer does not produce numbers.</p>
  </section>
</template>

<style scoped>
.decisions {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-top: 14px;
  border-top: 1px solid var(--pn-border-strong);
}

.headline {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.big {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 2px 0;
}

.big :deep(.pn-score) {
  width: 44px;
  height: 36px;
  font-size: 16px;
}

.big h2 {
  font-size: 34px;
  line-height: 1.05;
  font-style: italic;
}

/* A label with no short head reads as a sentence, not a headline. */
.big h2.long {
  font-size: var(--pn-text-lg);
  font-style: normal;
  line-height: 1.35;
}

.full {
  font: 400 var(--pn-read-size) / 1.5 var(--pn-font-read);
  max-width: var(--pn-reading-measure);
}

.edit {
  width: 80px;
  min-height: 26px;
  padding: 2px 6px;
}

.note {
  font-size: var(--pn-text-xs);
}
</style>
