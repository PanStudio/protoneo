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
            <span class="sw" :style="{ background: record?.roster.color(p) }" />{{ record?.roster.short(p) ?? p }}
          </th>
          <th class="dec">Decision</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in rows" :key="r.criterionId" :class="{ contested: r.contested }">
          <th scope="row" class="crit">
            {{ r.title }}
            <span v-if="r.contested" class="flag" :title="`Unresolved: panel scores span ${spread(r.values)}`">open · {{ spread(r.values) }}</span>
            <span v-if="r.edited" class="flag edited">edited</span>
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
  padding: 5px 6px;
  border-bottom: 1px solid var(--pn-border);
  text-align: left;
  white-space: nowrap;
}

thead th {
  font-size: var(--pn-text-xs);
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--pn-text-faint);
  border-bottom: 1px solid var(--pn-border-strong);
}

.who {
  text-align: center;
}

.sw {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 5px;
  vertical-align: 1px;
}

.crit {
  font-weight: 500;
  font-size: var(--pn-text-sm);
  white-space: normal;
  min-width: 130px;
}

thead .crit {
  font-size: var(--pn-text-xs);
}

.cell {
  text-align: center;
  padding: 3px 1px;
}

/* In a narrow pane the decision's label and reference go under its cell rather than
   pushing the table past the pane. */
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
  white-space: nowrap;
  font-weight: 600;
  /* A label with no short head stays on one line, cut, with the whole of it in the title. */
  max-width: 22ch;
  overflow: hidden;
  text-overflow: ellipsis;
}

.flag {
  display: table;
  margin-top: 3px;
  padding: 0 5px;
  border: 1px solid var(--pn-signal);
  color: var(--pn-signal);
  font-size: var(--pn-text-xs);
  font-weight: 500;
}

.flag.edited {
  border-color: var(--pn-warn);
  color: var(--pn-warn);
}

</style>
