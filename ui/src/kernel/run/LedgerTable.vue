<script setup lang="ts">
// The argument ledger as a filterable table. Rows expand to show the full
// event with its citations. Flagged verification is marked on every row.
import { computed, nextTick, reactive, ref, watch } from 'vue'
import VerifyMark from '../record/VerifyMark.vue'
import PEmpty from '../ui/PEmpty.vue'
import { formatValue, type CitationSelection, type Criterion, type LedgerEntry } from './adapters'
import { eventText, isFlagged, type Roster } from './display'
import EventItem from './EventItem.vue'

const props = defineProps<{
  entries: readonly LedgerEntry[]
  roster: Roster
  criteria: readonly Criterion[]
  /** Event to reveal and mark, for example from the crux list. */
  highlight?: string | null
  /** The run has ended, so no more events will arrive. */
  ended?: boolean
}>()
const emit = defineEmits<{ citation: [selection: CitationSelection] }>()

const filters = reactive({ kind: '', speaker: '', criterion: '', validity: '', verification: '', text: '' })
const open = ref<Set<string>>(new Set())
const rowEls = new Map<string, Element>()

const kinds = computed(() => [...new Set(props.entries.map((e) => e.kind))].sort())
const speakers = computed(() => [...new Set(props.entries.map((e) => e.speaker))].sort())
// A filter shows only when it can narrow what is here, or is already set.
const can = computed(() => ({
  kind: kinds.value.length > 1 || !!filters.kind,
  speaker: speakers.value.length > 1 || !!filters.speaker,
  criterion: new Set(props.entries.map((e) => e.criterionId)).size > 1 || !!filters.criterion,
  validity: props.entries.some((e) => e.valid === false) || !!filters.validity,
  verification: new Set(props.entries.map((e) => e.verification)).size > 1 || !!filters.verification,
  text: props.entries.length > 1 || !!filters.text,
}))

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
      (!text || eventText(e).toLowerCase().includes(text) || e.text.toLowerCase().includes(text) || e.eventId === text),
  )
})
// A column no event fills is left out rather than printed as a row of dashes.
const show = computed(() => ({
  criterion: props.entries.some((e) => e.criterionId),
  evidence: props.entries.some((e) => e.verification !== 'not_applicable' || e.citations.length > 0),
}))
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
    <form v-if="Object.values(can).some(Boolean)" class="filters" @submit.prevent>
      <select v-if="can.kind" v-model="filters.kind" class="pn-input" aria-label="Kind">
        <option value="">All kinds</option>
        <option v-for="k in kinds" :key="k" :value="k">{{ k }}</option>
      </select>
      <select v-if="can.speaker" v-model="filters.speaker" class="pn-input" aria-label="Speaker">
        <option value="">All speakers</option>
        <option v-for="s in speakers" :key="s" :value="s">{{ roster.label(s) }}</option>
      </select>
      <select v-if="can.criterion" v-model="filters.criterion" class="pn-input" aria-label="Criterion">
        <option value="">All criteria</option>
        <option v-for="c in criteria" :key="c.criterionId" :value="c.criterionId">{{ c.title }}</option>
      </select>
      <select v-if="can.validity" v-model="filters.validity" class="pn-input" aria-label="Validity">
        <option value="">Any validity</option>
        <option value="valid">Valid only</option>
        <option value="invalid">Withdrawn only</option>
      </select>
      <select v-if="can.verification" v-model="filters.verification" class="pn-input" aria-label="Verification">
        <option value="">Any verification</option>
        <option value="flagged">Flagged</option>
        <option value="verified">Verified</option>
        <option value="not_applicable">Not applicable</option>
      </select>
      <input v-if="can.text" v-model="filters.text" class="pn-input search" type="search" placeholder="Search text or event id" aria-label="Search" />
    </form>

    <PEmpty v-if="entries.length === 0 && ended" title="No ledger events">
      The run ended before any seat spoke.
    </PEmpty>
    <PEmpty v-else-if="entries.length === 0" title="No ledger events yet">
      Events appear here as seats speak and stances commit.
    </PEmpty>
    <PEmpty v-else-if="rows.length === 0" title="No events match these filters" />
    <div v-else class="scroll">
      <table class="pn-table pn-table--stack">
        <thead>
          <tr>
            <th scope="col" class="c-id">Event</th>
            <th scope="col" class="c-who">Speaker</th>
            <th scope="col" class="c-kind">Kind</th>
            <th v-if="show.criterion" scope="col" class="c-crit">Criterion</th>
            <th scope="col">Text</th>
            <th v-if="show.evidence" scope="col" class="c-ev">Evidence</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="e in rows" :key="e.eventId">
            <tr
              :ref="(el) => bindRow(e.eventId, el)"
              class="row"
              :class="{ marked: e.eventId === highlight, invalid: e.valid === false, open: open.has(e.eventId) }"
              @click="toggle(e.eventId)"
            >
              <td data-label="Event" class="mono pn-cell-meta">
                <button type="button" class="expand" :aria-expanded="open.has(e.eventId)" :aria-label="`Event ${e.eventId}, show details`" @click.stop="toggle(e.eventId)">{{ e.eventId }}</button>
              </td>
              <td data-label="Speaker" class="pn-cell-meta">
                <span class="pn-who" :style="{ '--who': roster.color(e.speaker) }" :title="roster.label(e.speaker)">{{ roster.short(e.speaker) }}</span>
              </td>
              <td data-label="Kind" class="pn-cell-meta">{{ e.kind }}</td>
              <td v-if="show.criterion" data-label="Criterion" :class="['crit pn-cell-meta', { 'pn-cell-empty': !e.criterionId }]">
                <template v-if="e.criterionId">{{ criteria.find((c) => c.criterionId === e.criterionId)?.title ?? e.criterionId }}<template v-if="e.value !== null">: {{ formatValue(e.value) }}</template></template>
                <span v-else class="pn-faint">–</span>
              </td>
              <td data-label="Text" class="text pn-cell-bare">
                <span class="clamp"><span v-if="e.valid === false" class="withdrawn">Withdrawn · </span>{{ eventText(e) }}</span>
              </td>
              <td v-if="show.evidence" data-label="Evidence" :class="['ev pn-cell-bare', { empty: e.verification === 'not_applicable' && !e.citations.length }]">
                <VerifyMark :status="e.verification === 'not_applicable' ? null : e.verification" />
                <span v-if="e.citations.length > 0" class="cites pn-num">{{ e.citations.length }} cited</span>
              </td>
            </tr>
            <tr v-if="open.has(e.eventId)" class="detail">
              <td :colspan="4 + Number(show.criterion) + Number(show.evidence)"><EventItem :event="e" :roster="roster" show-speaker @citation="emit('citation', $event)" /></td>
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
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-3);
}

.top h2 {
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.top {
  margin-bottom: var(--pn-space-2);
}

.count {
  font-size: var(--pn-text-xs);
}

.filters {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
  margin-bottom: var(--pn-space-3);
}

.filters .pn-input {
  width: auto;
  flex: 0 1 150px;
  min-width: 0;
  height: var(--pn-control-height-sm);
  min-height: var(--pn-control-height-sm);
  padding-block: 0;
  font-size: var(--pn-text-xs);
}

.filters .pn-input:not(:focus) {
  border-color: var(--pn-border-control);
}

.filters .search {
  flex: 1 1 200px;
}

.scroll {
  position: relative;
  overflow: auto;
  max-height: 640px;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.scroll thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: var(--pn-surface);
}

@media (min-width: 601px) {
  .scroll table {
    table-layout: fixed;
  }

  .c-id {
    width: 64px;
  }

  .c-who {
    width: 136px;
  }

  .c-kind {
    width: 96px;
  }

  .c-crit {
    width: 168px;
  }

  .c-ev {
    width: 148px;
  }
}

/* Paper: every row, and the words get the width. */
@media print {
  .scroll {
    max-height: none;
    overflow: visible;
  }

  .c-id {
    width: 44px;
  }

  .c-who {
    width: 104px;
  }

  .c-kind {
    width: 72px;
  }

  .c-crit {
    width: 112px;
  }

  .c-ev {
    width: 92px;
  }
}

.row {
  cursor: pointer;
}

.row:hover,
.row:focus-within {
  background: var(--pn-surface-muted);
}

.expand {
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
  color: inherit;
  cursor: pointer;
}


.row.marked {
  background: var(--pn-accent-soft);
}

.row.invalid .text {
  text-decoration: line-through;
  color: var(--pn-text-faint);
}

.withdrawn {
  display: inline-block;
  text-decoration: none;
  font-weight: 600;
}

.mono {
  font-family: var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.clamp {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  line-height: 1.4;
}

.row.open .clamp {
  display: block;
}

.cites {
  display: inline-block;
  margin-left: var(--pn-space-1);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.detail td {
  background: var(--pn-surface-muted);
}

.crit {
  overflow-wrap: anywhere;
}

@media (max-width: 600px) {
  .filters .pn-input {
    flex: 1 1 calc(50% - var(--pn-space-2));
  }

  .filters .search {
    flex-basis: 100%;
  }

  /* Stacked rows keep clear of the card's edge, and a row without evidence prints no empty label. */
  tbody tr {
    padding-inline: var(--pn-space-3);
  }

  .ev.empty {
    display: none;
  }

  /* A criterion is a title, too long to join the meta line: it takes a line of its own, with no leading dot. */
  td.crit {
    flex-basis: 100%;
  }

  td.crit::before {
    content: none;
  }
}
</style>
