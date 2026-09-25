<script setup lang="ts">
// Decisions per criterion, copied from the ledger into `structured` (rule 7).
// In edit mode the decided value can be overridden; edited values are
// protected and marked.
import { computed } from 'vue'
import type { Report } from '../../kernel/report/adapters'
import { touchesProtected } from '../../kernel/report/edit'

const props = defineProps<{ report: Report; editing: boolean; drafts: Readonly<Record<string, unknown>> }>()
const emit = defineEmits<{ draft: [path: string, value: unknown] }>()

interface Row {
  criterionId: string
  title: string
  value: unknown
  label: string | null
  method: string
  status: string
  distribution: string
  path: string
  edited: boolean
}

function obj(v: unknown): Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : {}
}

const rows = computed<Row[]>(() => {
  const decisions = obj(props.report.structured.decisions)
  const distributions = obj(props.report.structured.distributions)
  return Object.entries(decisions).map(([criterionId, raw]) => {
    const d = obj(raw)
    const dist = obj(distributions[criterionId])
    const path = `decisions.${criterionId}.value`
    return {
      criterionId,
      title: typeof d.title === 'string' ? d.title : criterionId,
      value: d.value ?? null,
      label: typeof d.label === 'string' ? d.label : null,
      method: typeof d.method === 'string' ? d.method : '',
      status: typeof d.status === 'string' ? d.status : '',
      distribution: Object.entries(dist).map(([who, v]) => `${who}: ${String(v)}`).join(', '),
      path,
      edited: touchesProtected(`decisions.${criterionId}`, props.report.protectedFields),
    }
  })
})

function show(row: Row): string {
  if (row.value === null) return row.status === 'no_decision' ? 'No decision' : 'Unresolved'
  return row.label && row.label !== String(row.value) ? `${String(row.value)} (${row.label})` : String(row.value)
}

function draftOf(row: Row): string {
  const v = row.path in props.drafts ? props.drafts[row.path] : row.value
  return v === null || v === undefined ? '' : String(v)
}

function onInput(row: Row, event: Event): void {
  const text = (event.target as HTMLInputElement).value.trim()
  // Keep numbers numeric so an unchanged value does not count as an edit.
  const value = text === '' ? null : typeof row.value === 'number' && !Number.isNaN(Number(text)) ? Number(text) : text
  emit('draft', row.path, value)
}
</script>

<template>
  <section class="decisions" aria-labelledby="decisions-heading">
    <h2 id="decisions-heading">Decisions</h2>
    <p v-if="rows.length === 0" class="muted">This report has no decisions.</p>
    <table v-else>
      <thead>
        <tr><th>Criterion</th><th>Decision</th><th>Method</th><th>Panel</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.criterionId">
          <td>{{ row.title }}</td>
          <td>
            <input v-if="editing" class="pn-input" :value="draftOf(row)" :aria-label="`Decision for ${row.title}`" @input="onInput(row, $event)" />
            <template v-else>{{ show(row) }}</template>
            <span v-if="row.edited" class="pn-badge" data-tone="warn" title="Edited by a person; later builds keep this value">edited</span>
          </td>
          <td>{{ row.method }}</td>
          <td class="dist">{{ row.distribution }}</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<style scoped>
.decisions {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

h2 {
  font-size: 15px;
}

table {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
}

th,
td {
  text-align: left;
  padding: var(--pn-space-1) var(--pn-space-3) var(--pn-space-1) 0;
  border-bottom: 1px solid var(--pn-border);
  vertical-align: top;
}

th {
  color: var(--pn-text-muted);
  font-weight: 600;
}

td .pn-badge {
  margin-left: var(--pn-space-2);
}

.dist {
  color: var(--pn-text-muted);
}

.muted {
  margin: 0;
  color: var(--pn-text-muted);
}
</style>
