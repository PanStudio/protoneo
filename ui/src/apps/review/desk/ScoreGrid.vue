<script setup lang="ts">
// Every seat's score on every criterion as one table: criteria down, seats
// across, the spread at the end of each row. A row the seats split on carries
// the vermilion diamond; nothing else on the grid is red.
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'

export interface GridSeat {
  id: string
  label: string
  color: string
}

export interface GridRow {
  criterionId: string
  title: string
  min: number
  max: number
  cells: Record<string, number | null>
  median: number | null
  spread: number | null
}

defineProps<{ seats: readonly GridSeat[]; rows: readonly GridRow[] }>()

/** Two points apart on a five-point scale is a split worth reading. */
const SPLIT = 2

function fmt(n: number | null): string {
  return n === null ? '–' : Number.isInteger(n) ? String(n) : n.toFixed(1)
}
</script>

<template>
  <div class="wrap pn-scroll-x" role="region" aria-label="Scores by seat" tabindex="0">
    <table class="grid">
      <caption class="pn-sr-only">Each seat's score on each criterion, with the median and the spread</caption>
      <thead>
        <tr>
          <th scope="col" class="crit">Criterion</th>
          <th v-for="s in seats" :key="s.id" scope="col" class="seat">
            <span class="pn-who" :style="{ '--who': s.color }">{{ s.label }}</span>
          </th>
          <th scope="col" class="num">Median</th>
          <th scope="col" class="num">Spread</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in rows" :key="r.criterionId" :class="{ split: (r.spread ?? 0) >= SPLIT }">
          <th scope="row" class="crit">{{ r.title }}</th>
          <td v-for="s in seats" :key="s.id" class="cell">
            <PScoreCell size="sm" :value="r.cells[s.id] ?? null" :min="r.min" :max="r.max" :title="`${s.label} on ${r.title}`" />
          </td>
          <td class="num pn-num">{{ fmt(r.median) }}</td>
          <td class="num pn-num spread">
            <i v-if="(r.spread ?? 0) >= SPLIT" class="diamond" aria-hidden="true" />
            {{ fmt(r.spread) }}
            <span v-if="(r.spread ?? 0) >= SPLIT" class="pn-sr-only">, the seats split</span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
/* Positioned, so the hidden words scroll with the grid instead of widening the page. */
.wrap {
  position: relative;
  min-width: 0;
}

.grid {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--pn-text-sm);
}

th,
td {
  padding: 7px 8px;
  border-bottom: 1px solid var(--pn-border);
  text-align: center;
  vertical-align: middle;
}

thead th {
  padding-top: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  font-weight: 550;
  white-space: nowrap;
}

/* The criterion stays in view while a phone scrolls the seats. */
.crit {
  position: sticky;
  left: 0;
  z-index: 1;
  min-width: 132px;
  padding-left: 0;
  background: var(--pn-bg);
  text-align: left;
  font-weight: 550;
}

thead .crit {
  font-weight: 550;
}

.cell :deep(.pn-score) {
  margin-inline: auto;
}

.num {
  width: 64px;
  color: var(--pn-text-muted);
  white-space: nowrap;
}

.spread {
  text-align: left;
}

.split .spread {
  color: var(--pn-text);
  font-weight: 650;
}

.diamond {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 4px;
  background: var(--pn-signal);
  transform: rotate(45deg);
  vertical-align: 1px;
}

tbody tr:last-child th,
tbody tr:last-child td {
  border-bottom: 0;
}
</style>
