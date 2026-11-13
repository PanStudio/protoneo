<script setup lang="ts">
// Criteria and their scales. Read mode shows the rubric as a reviewer sees
// it; edit mode changes titles, descriptions, scales, labels and rules.
import PButton from '../../../kernel/ui/PButton.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import type { Criterion } from './store'

defineProps<{ editing: boolean }>()
const criteria = defineModel<Criterion[]>({ required: true })

const RULES: { id: Criterion['decision_rule']; label: string }[] = [
  { id: 'median', label: 'Median of the panel' },
  { id: 'mean', label: 'Mean of the panel' },
  { id: 'majority', label: 'Majority' },
  { id: 'chair', label: 'Decided by the synthesizer' },
  { id: 'none', label: 'Not decided (feedback only)' },
]

function steps(c: Criterion): number[] {
  const { min, max, step } = c.scale
  if (c.scale.kind !== 'ordinal' && c.scale.kind !== 'numeric') return []
  if (min === null || min === undefined || max === null || max === undefined) return []
  const s = step || 1
  const n = Math.floor((max - min) / s)
  return n > 0 && n <= 10 ? Array.from({ length: n + 1 }, (_, i) => min + i * s) : []
}

function setLabels(c: Criterion, text: string): void {
  c.scale.labels = text.split(',').map((x) => x.trim()).filter(Boolean)
}

function add(): void {
  const n = criteria.value.length + 1
  criteria.value = [
    ...criteria.value,
    {
      criterion_id: `criterion_${n}`,
      title: `Criterion ${n}`,
      description: '',
      decision_rule: 'median',
      scale: { kind: 'ordinal', min: 1, max: 5, step: 1, labels: [], options: [] },
    },
  ]
}

function remove(i: number): void {
  criteria.value = criteria.value.filter((_, j) => j !== i)
}
</script>

<template>
  <div class="crit">
    <article v-for="(c, i) in criteria" :id="editing ? undefined : `criterion-${c.criterion_id}`" :key="i" class="c">
      <template v-if="!editing">
        <div class="head">
          <h3>{{ c.title }}</h3>
          <span class="pn-faint rule">{{ RULES.find((r) => r.id === c.decision_rule)?.label }}</span>
        </div>
        <p v-if="c.description" class="pn-prose pn-muted">{{ c.description }}</p>
        <div v-if="steps(c).length" class="scale">
          <span v-for="(v, k) in steps(c)" :key="v" class="step">
            <PScoreCell :value="v" :min="c.scale.min ?? 1" :max="c.scale.max ?? 5" size="sm" />
            <span v-if="c.scale.labels[k]" class="pn-faint">{{ c.scale.labels[k] }}</span>
          </span>
        </div>
        <p v-else class="pn-faint">{{ c.scale.kind }} scale<template v-if="c.scale.options.length">: {{ c.scale.options.join(', ') }}</template></p>
      </template>
      <template v-else>
        <div class="grid">
          <label class="f wide"><span>Title</span><input v-model="c.title" class="pn-input" /></label>
          <label class="f id"><span>Id</span><input v-model="c.criterion_id" class="pn-input pn-mono" pattern="[a-z][a-z0-9_]*" /></label>
          <label class="f full"><span>What the panel judges</span><textarea v-model="c.description" class="pn-input" rows="2" /></label>
          <label class="f kind"><span>Scale</span>
            <select v-model="c.scale.kind" class="pn-input">
              <option value="ordinal">Ordinal</option><option value="numeric">Numeric</option>
              <option value="categorical">Categories</option><option value="boolean">Yes or no</option><option value="text">Text</option>
            </select>
          </label>
          <label class="f"><span>From</span><input v-model.number="c.scale.min" class="pn-input" type="number" /></label>
          <label class="f"><span>To</span><input v-model.number="c.scale.max" class="pn-input" type="number" /></label>
          <label class="f rule-f"><span>Decision</span>
            <select v-model="c.decision_rule" class="pn-input"><option v-for="r in RULES" :key="r.id" :value="r.id">{{ r.label }}</option></select>
          </label>
          <label class="f full"><span>Labels, low to high, comma separated</span>
            <input :value="c.scale.labels.join(', ')" class="pn-input" placeholder="Reject, Weak reject, Borderline, Accept, Strong accept" @change="setLabels(c, ($event.target as HTMLInputElement).value)" />
          </label>
        </div>
        <PButton class="rm" size="sm" variant="ghost" icon="close" :disabled="criteria.length <= 1" @click="remove(i)">Remove criterion</PButton>
      </template>
    </article>
    <PButton v-if="editing" icon="plus" @click="add">Add criterion</PButton>
  </div>
</template>

<style scoped>
/* A criterion is an object the panel scores: a card each. */
.crit {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: var(--pn-space-2);
  padding-top: var(--pn-space-3);
}

.crit > :deep(.pn-btn) {
  align-self: flex-start;
}

.c {
  scroll-margin-top: 20px;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-4);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.c .pn-prose {
  max-width: 76ch;
  font-size: var(--pn-text-sm);
}

.head {
  display: flex;
  align-items: baseline;
  gap: 12px;
  flex-wrap: wrap;
}

h3 {
  font-size: var(--pn-text-md);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.rule {
  margin-left: auto;
  font-size: var(--pn-text-sm);
}

.scale {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
  font-size: var(--pn-text-sm);
}

.step {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.wide {
  grid-column: span 3;
}

.full {
  grid-column: 1 / -1;
}
.pn-mono { font-size: var(--pn-text-xs); }

@media (max-width: 700px) {
  .grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  /* From and To share a row; every other field takes the width. */
  .wide,
  .id,
  .kind,
  .rule-f {
    grid-column: 1 / -1;
  }
}

.rm {
  align-self: flex-end;
}
</style>
