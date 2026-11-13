<script setup lang="ts">
// Criteria by panelists: each current score as a diverging cell, the decision
// the ledger recorded, and the spread. A contested row is marked so the split
// is visible before anyone reads prose (rule 8).
import PScoreCell from '../ui/PScoreCell.vue'
import { useRecord } from './context'
import EventRef from './EventRef.vue'
import type { GridRow } from './grid'
import { fullLabel, shortLabel } from './label'


defineProps<{ rows: readonly GridRow[]; participants: readonly string[] }>()
const record = useRecord()

/** How far apart the panel's scores sit: points on a numeric scale, or a split on a boolean one. */
function spread(values: Readonly<Record<string, number | boolean | null>>): string {
  const all = Object.values(values)
  if (all.some((x) => typeof x === 'boolean')) return new Set(all.filter((x) => typeof x === 'boolean')).size > 1 ? 'yes/no split' : 'no split'
  const v = all.filter((x): x is number => typeof x === 'number')
  return `${v.length > 1 ? Math.max(...v) - Math.min(...v) : 0} pt`
}

function label(row: GridRow): string | null {
  const d = row.decision
  if (!d || d.value === null) return null
  if (d.label) return d.label
  if (typeof d.value === 'number' && row.labels.length) return row.labels[Math.round(d.value - row.min)] ?? null
  return null
}
</script>

<template>
  <div class="pn-scroll-x">
    <table class="grid">
      <thead>
        <tr>
          <th class="crit">Criterion</th>
          <th v-for="p in participants" :key="p" class="who" :title="record?.roster.label(p)">
            <span class="pn-who" :style="{ '--who': record?.roster.color(p) }">{{ record?.roster.short(p) ?? p }}</span>
          </th>
          <th class="dec">Decision</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in rows" :key="r.criterionId" :class="{ contested: r.contested }">
          <th scope="row" class="crit">
            {{ r.title }}
            <span v-if="r.contested" class="flag open" :title="`Unresolved: panel scores span ${spread(r.values)}`">Open · {{ spread(r.values) }}</span>
            <span v-if="r.edited" class="flag edited">Edited</span>
          </th>
          <td v-for="p in participants" :key="p" class="cell">
            <PScoreCell :value="r.values[p] ?? null" :min="r.min" :max="r.max" :title="`${record?.roster.label(p) ?? p} on ${r.title}`" />
          </td>
          <td class="dec">
            <slot name="decision" :row="r">
              <span class="d">
                <PScoreCell :value="r.decision?.value ?? null" :min="r.min" :max="r.max" :title="`Decision on ${r.title}`" />
                <span class="lbl" :title="label(r) ? fullLabel(label(r)!) : undefined">{{ label(r) ? shortLabel(label(r)!) : r.decision?.value === null || !r.decision ? 'Undecided' : '' }}</span>
                <EventRef v-if="r.decision?.eventId" :ids="[r.decision.eventId]" :label="r.decision.eventId" />
              </span>
            </slot>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.grid {
  border-collapse: collapse;
  width: 100%;
  font-size: var(--pn-text-sm);
}

th,
td {
  padding: 8px 6px;
  border-bottom: 1px solid var(--pn-border);
  text-align: left;
  white-space: nowrap;
}

tbody tr:last-child > * {
  border-bottom: 0;
}

thead th {
  padding-block: 10px;
  font-size: var(--pn-label-size);
  font-weight: 550;
  font-stretch: 92%;
  letter-spacing: 0.012em;
  color: var(--pn-text-faint);
}

.who {
  text-align: center;
}

.who .pn-who {
  font-weight: inherit;
  color: var(--pn-text-muted);
}

.crit {
  padding-left: var(--pn-space-4);
  font-weight: 500;
  font-size: var(--pn-text-sm);
  line-height: 1.35;
  white-space: normal;
  min-width: 150px;
}

.cell {
  text-align: center;
  padding: 6px 2px;
}

/* The decision is the ledger's, not a seat's: a hairline sets it apart. In a narrow pane
   its label and reference go under its cell rather than pushing the table past the pane. */
.dec {
  padding-inline: var(--pn-space-3) var(--pn-space-4);
  border-left: 1px solid var(--pn-border);
}

td.dec {
  white-space: normal;
}

.d {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
}

.lbl {
  /* A label with no short head is cut at two lines, with the whole of it in the title. */
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  max-width: 24ch;
  overflow: hidden;
  font-weight: 550;
  line-height: 1.35;
}

/* A contested row carries the crux diamond; the words stay in ink. */
.flag {
  display: flex;
  align-items: center;
  gap: 6px;
  width: fit-content;
  margin-top: 4px;
  padding: 1px 7px;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface-muted);
  color: var(--pn-text-muted);
  font-size: 12.5px;
  font-weight: 550;
  white-space: nowrap;
}

.flag.open {
  background: var(--pn-signal-soft);
  color: var(--pn-text);
}

.flag.open::before {
  content: '';
  width: 7px;
  height: 7px;
  rotate: 45deg;
  background: var(--pn-signal);
}
</style>
