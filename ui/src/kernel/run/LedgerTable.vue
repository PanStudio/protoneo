<script setup lang="ts">
// The argument ledger as a filterable table. Rows expand to show the full
// event with its citations. Flagged verification is marked on every row.
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { formatValue, type CitationSelection, type Criterion, type LedgerEntry } from './adapters'
import { isFlagged, verificationLabel, verificationTone, type Roster } from './display'
import EventItem from './EventItem.vue'

const props = defineProps<{
  entries: readonly LedgerEntry[]
  roster: Roster
  criteria: readonly Criterion[]
  /** Event to reveal and mark, for example from the crux list. */
  highlight?: string | null
}>()
const emit = defineEmits<{ citation: [selection: CitationSelection] }>()

const filters = reactive({ kind: '', speaker: '', criterion: '', validity: '', verification: '', text: '' })
const open = ref<Set<string>>(new Set())
const rowEls = new Map<string, Element>()

const kinds = computed(() => [...new Set(props.entries.map((e) => e.kind))].sort())
const speakers = computed(() => [...new Set(props.entries.map((e) => e.speaker))].sort())

const rows = computed(() => {
  const text = filters.text.trim().toLowerCase()
  return props.entries.filter(
    (e) =>
      (!filters.kind || e.kind === filters.kind) &&
      (!filters.speaker || e.speaker === filters.speaker) &&
      (!filters.criterion || e.criterionId === filters.criterion) &&
      (!filters.validity || (filters.validity === 'valid' ? e.valid !== false : e.valid === false)) &&
      (!filters.verification ||
        (filters.verification === 'flagged' ? isFlagged(e.verification) : e.verification === filters.verification)) &&
      (!text || e.text.toLowerCase().includes(text) || e.eventId === text),
  )
})
const flaggedCount = computed(() => props.entries.filter((e) => isFlagged(e.verification)).length)

function toggle(eventId: string): void {
  const next = new Set(open.value)
  if (!next.delete(eventId)) next.add(eventId)
  open.value = next
}

function clearFilters(): void {
  Object.assign(filters, { kind: '', speaker: '', criterion: '', validity: '', verification: '', text: '' })
}

function bindRow(eventId: string, el: unknown): void {
  if (el instanceof Element) rowEls.set(eventId, el)
  else rowEls.delete(eventId)
}

watch(
  () => props.highlight,
  async (eventId) => {
    if (!eventId) return
    if (!rows.value.some((e) => e.eventId === eventId)) clearFilters()
    open.value = new Set([...open.value, eventId])
    await nextTick()
    rowEls.get(eventId)?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
  },
)
</script>

<template>
  <section class="pn-panel" aria-labelledby="ledger-heading">
    <header class="top">
      <h2 id="ledger-heading">Ledger</h2>
      <span class="pn-muted count">{{ rows.length }} of {{ entries.length }} events</span>
      <span v-if="flaggedCount > 0" class="pn-badge" data-tone="warn">{{ flaggedCount }} flagged</span>
    </header>
    <form class="filters" @submit.prevent>
      <select v-model="filters.kind" class="pn-input" aria-label="Kind">
        <option value="">All kinds</option>
        <option v-for="k in kinds" :key="k" :value="k">{{ k }}</option>
      </select>
      <select v-model="filters.speaker" class="pn-input" aria-label="Speaker">
        <option value="">All speakers</option>
        <option v-for="s in speakers" :key="s" :value="s">{{ roster.label(s) }}</option>
      </select>
      <select v-model="filters.criterion" class="pn-input" aria-label="Criterion">
        <option value="">All criteria</option>
        <option v-for="c in criteria" :key="c.criterionId" :value="c.criterionId">{{ c.title }}</option>
      </select>
      <select v-model="filters.validity" class="pn-input" aria-label="Validity">
        <option value="">Valid and withdrawn</option>
        <option value="valid">Valid only</option>
        <option value="invalid">Withdrawn only</option>
      </select>
      <select v-model="filters.verification" class="pn-input" aria-label="Verification">
        <option value="">Any verification</option>
        <option value="flagged">Flagged</option>
        <option value="verified">Verified</option>
        <option value="not_applicable">Not applicable</option>
      </select>
      <input v-model="filters.text" class="pn-input search" type="search" placeholder="Search text or event id" aria-label="Search" />
    </form>

    <p v-if="entries.length === 0" class="pn-muted">The ledger is empty.</p>
    <div v-else class="scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">Event</th>
            <th scope="col">Speaker</th>
            <th scope="col">Kind</th>
            <th scope="col">Criterion</th>
            <th scope="col">Text</th>
            <th scope="col">Evidence</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="e in rows" :key="e.eventId">
            <tr
              :ref="(el) => bindRow(e.eventId, el)"
              class="row"
              :class="{ marked: e.eventId === highlight, invalid: e.valid === false }"
              tabindex="0"
              :aria-expanded="open.has(e.eventId)"
              @click="toggle(e.eventId)"
              @keydown.enter="toggle(e.eventId)"
            >
              <td class="mono">{{ e.eventId }}</td>
              <td>
                <span class="pn-dot" :style="{ background: roster.color(e.speaker) }" /> {{ roster.label(e.speaker) }}
              </td>
              <td>{{ e.kind }}</td>
              <td>
                <template v-if="e.criterionId">{{ e.criterionId }}<template v-if="e.value !== null">: {{ formatValue(e.value) }}</template></template>
              </td>
              <td class="text">{{ e.text }}</td>
              <td>
                <span v-if="verificationLabel(e.verification)" class="pn-badge" :data-tone="verificationTone(e.verification)">
                  {{ verificationLabel(e.verification) }}
                </span>
                <span v-if="e.citations.length > 0" class="cites">{{ e.citations.length }} cited</span>
              </td>
            </tr>
            <tr v-if="open.has(e.eventId)" class="detail">
              <td colspan="6"><EventItem :event="e" :roster="roster" show-speaker @citation="emit('citation', $event)" /></td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.top {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-3);
}

.top h2 {
  font-size: 14px;
}

.count {
  font-size: var(--pn-text-xs);
}

.filters {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}

.filters .pn-input {
  width: auto;
  flex: 0 1 180px;
  min-width: 0;
}

.filters .search {
  flex: 1 1 200px;
}

.scroll {
  overflow: auto;
  max-height: 560px;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

th {
  position: sticky;
  top: 0;
  background: var(--pn-surface);
  text-align: left;
  font-weight: 600;
  color: var(--pn-text-muted);
  border-bottom: 1px solid var(--pn-border-strong);
  padding: var(--pn-space-1) var(--pn-space-2);
}

td {
  padding: var(--pn-space-1) var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border);
  vertical-align: top;
}

.row {
  cursor: pointer;
}

.row:hover,
.row:focus {
  background: var(--pn-bg);
  outline: none;
}

.row.marked {
  background: var(--pn-accent-soft);
}

.row.invalid .text {
  text-decoration: line-through;
  color: var(--pn-text-faint);
}

.mono {
  font-family: var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.text {
  max-width: 480px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cites {
  margin-left: var(--pn-space-1);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.detail td {
  background: var(--pn-bg);
}
</style>
