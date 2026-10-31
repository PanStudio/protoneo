<script setup lang="ts">
// How many completed submissions got each decision value, per criterion, so
// a chair sees whether the panel used the whole scale.
import { computed } from 'vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import type { CriterionInfo } from './model'

const props = defineProps<{ calibration: Record<string, Record<string, number>>; criteria: readonly CriterionInfo[] }>()

const rows = computed(() =>
  props.criteria.map((c) => {
    const counts = props.calibration[c.criterionId] ?? {}
    const steps: (number | string)[] = []
    for (let v = c.min; v <= c.max; v += 1) steps.push(v)
    // Values off the integer steps (a median of two, a categorical answer) still show.
    for (const k of Object.keys(counts)) if (!steps.some((s) => String(s) === k)) steps.push(Number.isNaN(Number(k)) ? k : Number(k))
    const bars = steps.map((v, i) => ({ value: v, count: counts[String(v)] ?? 0, label: typeof v === 'number' ? (c.labels[i] ?? null) : null }))
    const top = Math.max(1, ...bars.map((b) => b.count))
    return { c, bars, top }
  }),
)
</script>

<template>
  <div class="cal">
    <div v-for="r in rows" :key="r.c.criterionId" class="crit">
      <h3>{{ r.c.title }}</h3>
      <ul>
        <li v-for="b in r.bars" :key="String(b.value)" :title="b.label ?? undefined">
          <PScoreCell :value="b.value" :min="r.c.min" :max="r.c.max" size="sm" />
          <span class="track"><span class="bar" :style="{ width: `${(b.count / r.top) * 100}%` }" /></span>
          <span class="n pn-mono">{{ b.count }}</span>
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.cal {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 24px 40px;
}

h3 {
  font-size: var(--pn-text-sm);
  font-weight: 600;
  margin-bottom: 8px;
}

ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

li {
  display: flex;
  align-items: center;
  gap: 10px;
}

.track {
  flex: 1;
  height: 12px;
  background: var(--pn-surface-muted);
}

.bar {
  display: block;
  height: 100%;
  background: var(--pn-text-muted);
}

.n {
  width: 2.5em;
  text-align: right;
  font-size: var(--pn-text-sm);
}
</style>
