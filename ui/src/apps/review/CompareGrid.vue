<script setup lang="ts">
// The comparison grid: papers down, criteria across, every row ruled. Each
// criterion's head shows its scale and sorts by it; the foot gives the range
// each column holds across the papers shown, never an interval.
import { useRouter } from 'vue-router'
import PIcon from '../../kernel/ui/PIcon.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import type { Job } from './api'
import { jobStatus, roleLabel } from './format'
import type { Program } from './programs/store'

const props = defineProps<{ rows: Job[]; criteria: { id: string; title: string }[]; program?: Program }>()
const sortBy = defineModel<string | null>('sortBy', { required: true })
const router = useRouter()

const scale = (id: string) => props.program?.criteria.find((c) => c.criterion_id === id)?.scale
const valueOf = (job: Job, cid: string) => job.decisions.find((d) => d.criterionId === cid)?.value ?? null

/** The scale under a criterion's title, so a 2 reads against its ends. */
function range(cid: string): string {
  const s = scale(cid)
  if (!s) return ''
  if (s.kind === 'boolean') return 'Yes or no'
  if (typeof s.min === 'number' && typeof s.max === 'number') return `${s.min} to ${s.max}`
  return s.options.length ? `${s.options.length} options` : ''
}

function spread(cid: string): string {
  const values = props.rows.map((j) => valueOf(j, cid)).filter((v) => v !== null)
  if (!values.length) return 'None yet'
  if (values.every((v) => typeof v === 'boolean')) return `${values.filter(Boolean).length} of ${values.length} yes`
  if (values.every((v) => typeof v === 'number')) {
    const nums = values as number[]
    const lo = Math.min(...nums)
    const hi = Math.max(...nums)
    const fmt = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1))
    return lo === hi ? `All ${fmt(lo)}` : `${fmt(lo)} to ${fmt(hi)}`
  }
  const kinds = new Set(values.map(String)).size
  return kinds === 1 ? 'All the same' : `${kinds} different`
}

function sortOn(cid: string): void {
  sortBy.value = sortBy.value === cid ? null : cid
}
function open(event: MouseEvent, jobId: string): void {
  if ((event.target as HTMLElement).closest('a, button') || window.getSelection()?.toString()) return
  void router.push({ name: 'review-job', params: { jobId } })
}
</script>

<template>
  <div class="wrap pn-scroll-x">
    <table class="grid">
      <thead>
        <tr>
          <th scope="col" class="paper">Paper</th>
          <th v-for="c in criteria" :key="c.id" scope="col" :class="['c', { sorted: sortBy === c.id }]" :aria-sort="sortBy === c.id ? 'descending' : 'none'">
            <button type="button" class="sort" :aria-pressed="sortBy === c.id" @click="sortOn(c.id)">
              <span class="ct">{{ c.title }}</span>
              <span class="range">
                {{ range(c.id) }}
                <PIcon v-if="sortBy === c.id" name="down" :size="12" />
              </span>
            </button>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(j, i) in rows" :key="j.jobId" @click="open($event, j.jobId)">
          <th scope="row" class="paper">
            <span class="pc">
              <span class="n pn-num">{{ i + 1 }}</span>
              <span class="who">
                <RouterLink class="title pn-source-title" :to="{ name: 'review-job', params: { jobId: j.jobId } }">{{ j.title }}</RouterLink>
                <span class="meta">{{ roleLabel(j.role) }}<PStatus :status="jobStatus(j).status" :label="jobStatus(j).label" /></span>
              </span>
            </span>
          </th>
          <td v-for="c in criteria" :key="c.id" :data-label="c.title" :class="['c', { sorted: sortBy === c.id }]">
            <PScoreCell :value="valueOf(j, c.id)" :min="scale(c.id)?.min ?? undefined" :max="scale(c.id)?.max ?? undefined" :title="c.title" />
          </td>
        </tr>
      </tbody>
      <tfoot>
        <tr>
          <th scope="row" class="paper">Range across these papers</th>
          <td v-for="c in criteria" :key="c.id" :data-label="c.title" :class="['c', { sorted: sortBy === c.id }]">{{ spread(c.id) }}</td>
        </tr>
      </tfoot>
    </table>
  </div>
</template>

<style scoped>
.wrap {
  container: compare-grid / inline-size;
}

/* The grid: papers down, criteria across, every row ruled; the paper column
   stays put while wide programs scroll sideways. */
.grid {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
}

.grid th,
.grid td {
  padding: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  text-align: left;
  vertical-align: middle;
}

.grid thead th {
  vertical-align: bottom;
  padding-block: 0 var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border-strong);
  font-size: var(--pn-label-size);
  font-weight: 550;
  color: var(--pn-text-faint);
}

.grid .paper {
  position: sticky;
  left: 0;
  z-index: 1;
  min-width: 280px;
  max-width: 440px;
  background: var(--pn-grain) var(--pn-bg);
  padding-left: 0;
}

.grid thead .paper,
.grid tfoot .paper {
  padding-left: calc(20px + var(--pn-space-3));
}

tbody .paper {
  font-weight: 400;
}

/* Inside the cell, so the cell stays a table cell as wide as its column. */
.pc {
  display: flex;
  gap: var(--pn-space-3);
}

.n {
  flex: none;
  width: 20px;
  padding-top: 3px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
  text-align: right;
}

.who {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.title {
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  line-height: 1.3;
  text-wrap: pretty;
}

.title:hover {
  text-decoration: none;
  color: var(--pn-accent);
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px var(--pn-space-3);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

tbody tr {
  cursor: pointer;
}

tbody tr:hover > * {
  background: var(--pn-surface);
}

.c {
  min-width: 96px;
  text-align: center;
}

.grid .c {
  text-align: center;
}

/* The column the human sorted by carries their ink, faintly. */
.grid .c.sorted {
  background: var(--pn-ink-ground);
}

.grid thead .c.sorted {
  box-shadow: inset 0 -2px 0 var(--pn-ink);
}

.sort {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  width: 100%;
  padding: var(--pn-space-2) 0 0;
  border: 0;
  background: none;
  font: inherit;
  color: var(--pn-text-muted);
  cursor: pointer;
}

.sort:hover,
.sorted .sort {
  color: var(--pn-text);
}

.sort:focus-visible {
  outline: var(--pn-focus-ring);
  outline-offset: 2px;
}

.ct {
  line-height: 1.3;
  text-wrap: balance;
}

.range {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-weight: 400;
  font-family: var(--pn-font-mono);
  font-size: 11px;
  color: var(--pn-text-faint);
}

tfoot th,
tfoot td {
  border-bottom: 0;
  border-top: 1px solid var(--pn-border-strong);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

tfoot .paper {
  font-weight: 550;
  color: var(--pn-text);
}

/* A phone: each paper is a block, its criteria a ruled list of label and cell. */
@container compare-grid (max-width: 640px) {
  .grid,
  .grid tbody,
  .grid tfoot,
  .grid tr {
    display: block;
  }

  .grid thead {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
  }

  .grid tr {
    padding: var(--pn-space-4) 0;
    border-bottom: 1px solid var(--pn-border);
  }

  .grid th,
  .grid td {
    border: 0;
  }

  .grid .paper {
    position: static;
    min-width: 0;
    max-width: none;
    padding: 0 0 var(--pn-space-2);
    background: none;
  }

  .grid .c {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--pn-space-3);
    min-width: 0;
    padding: 3px 0 3px calc(20px + var(--pn-space-3));
    text-align: right;
  }

  .grid .c::before {
    content: attr(data-label);
    font-size: var(--pn-text-sm);
    color: var(--pn-text-muted);
    text-align: left;
  }

  .grid .c.sorted {
    background: none;
  }

  .grid .c.sorted::before {
    color: var(--pn-ink);
    font-weight: 550;
  }

  tfoot tr {
    border-top: 1px solid var(--pn-border-strong);
  }

  .grid tfoot .paper,
  .grid tfoot .c {
    padding-left: 0;
  }

  tbody tr:hover > * {
    background: none;
  }
}
</style>
