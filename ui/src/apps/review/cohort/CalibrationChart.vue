<script setup lang="ts">
// How many completed submissions got each decision value, per criterion, so
// a chair sees whether the panel used the whole scale.
import { computed } from 'vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import POwn from '../../../kernel/ui/POwn.vue'
import { calibrationBars, type CriterionInfo } from './model'

const props = defineProps<{ calibration: Record<string, Record<string, number>>; criteria: readonly CriterionInfo[] }>()

const rows = computed(() =>
  props.criteria.map((c) => {
    const bars = calibrationBars(c, props.calibration[c.criterionId] ?? {})
    const top = Math.max(1, ...bars.map((b) => b.count))
    return { c, bars, top }
  }),
)
</script>

<template>
  <POwn by="panel" label="Panel decisions"><div class="cal">
    <div v-for="r in rows" :key="r.c.criterionId" class="crit">
      <h3>{{ r.c.title }}</h3>
      <ul>
        <li v-for="b in r.bars" :key="String(b.value)" :title="b.label ?? undefined">
          <PScoreCell :value="b.value" :min="r.c.min" :max="r.c.max" size="sm" />
          <span class="track" role="img" :aria-label="`${b.count} ${b.count === 1 ? 'paper' : 'papers'} received ${b.label ?? b.value}`"><span class="bar" :style="{ width: `${(b.count / r.top) * 100}%` }" /></span>
          <span class="n pn-mono">{{ b.count }}</span>
        </li>
      </ul>
    </div>
  </div></POwn>
</template>

<style scoped>
.cal {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: var(--pn-space-5) var(--pn-gutter);
}

h3 {
  font-size: var(--pn-text-sm);
  font-weight: 600;
  margin-bottom: var(--pn-space-2);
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
  background: var(--pn-hatch);
}

.n {
  width: 2.5em;
  text-align: right;
  font-size: var(--pn-text-sm);
}
@media (max-width: 600px) {
  .cal { grid-template-columns: minmax(0, 1fr); }
}
</style>
