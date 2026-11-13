<script setup lang="ts">
// Explore a run's record: the argument map over the ledger with kind
// filters, the selected event with its quotes, and the full ledger table.
import { computed, ref, watch } from 'vue'
import type { CitationSelection } from '../run/adapters'
import LedgerTable from '../run/LedgerTable.vue'
import type { RunStore } from '../stores/run'
import PEmpty from '../ui/PEmpty.vue'
import PTabs from '../ui/PTabs.vue'
import ArgumentMap from './ArgumentMap.vue'
import { useRecord } from './context'
import EventCard from './EventCard.vue'
import SeatText from './SeatText.vue'

const props = defineProps<{ run: RunStore; focus?: string | null; /** Show the record as it stood at this ledger seq. */ asOf?: number | null }>()
const emit = defineEmits<{ citation: [selection: CitationSelection] }>()
const record = useRecord()

const KINDS = [
  { id: 'claim', label: 'Claims' },
  { id: 'question', label: 'Questions' },
  { id: 'challenge', label: 'Challenges' },
  { id: 'answer', label: 'Answers' },
  { id: 'support', label: 'Support' },
  { id: 'concession', label: 'Concessions' },
  { id: 'correction', label: 'Corrections' },
  { id: 'stance', label: 'Scores' },
  { id: 'decision', label: 'Decisions' },
  { id: 'note', label: 'Notes' },
]
const kinds = ref(new Set(['claim', 'question', 'challenge', 'answer', 'support', 'concession', 'correction', 'decision', 'note']))
const view = ref('map')
const selected = ref<string | null>(props.focus ?? null)
const ledger = computed(() => (props.asOf == null ? props.run.ledger : props.run.ledger.filter((e) => e.seq <= props.asOf!)))
const entry = computed(() => (selected.value ? (ledger.value.find((e) => e.eventId === selected.value) ?? null) : null))
const counts = computed(() => {
  const m = new Map<string, number>()
  for (const e of ledger.value) m.set(e.kind, (m.get(e.kind) ?? 0) + 1)
  return m
})
const related = computed(() => {
  const id = selected.value
  if (!id) return []
  return ledger.value.filter((e) => e.targets.includes(id) || (entry.value?.targets ?? []).includes(e.eventId))
})

function toggle(kind: string): void {
  const next = new Set(kinds.value)
  if (next.has(kind)) next.delete(kind)
  else next.add(kind)
  kinds.value = next
}

watch(() => props.focus, (f) => f && (selected.value = f))
</script>

<template>
  <div class="explorer">
    <PTabs v-model="view" label="Record views" :tabs="[{ id: 'map', label: 'Argument map' }, { id: 'ledger', label: 'Ledger', count: ledger.length }]" />
    <PEmpty v-if="!ledger.length" title="The ledger is empty" icon="graph">Events appear here as the panel speaks.</PEmpty>
    <template v-else-if="view === 'map'">
      <div class="filters">
        <button v-for="k in KINDS" :key="k.id" type="button" :class="['chip', { on: kinds.has(k.id) }]" :disabled="!counts.get(k.id)" @click="toggle(k.id)">
          {{ k.label }} <span class="pn-mono">{{ counts.get(k.id) ?? 0 }}</span>
        </button>
      </div>
      <ArgumentMap v-if="record" :entries="ledger" :roster="record.roster" :kinds="kinds" :selected="selected" @select="selected = $event" />
      <div class="detail">
        <p v-if="!entry" class="pn-faint">Select an event to read it, its quotes, and what it answers or what answers it.</p>
        <template v-else>
          <EventCard :entry="entry" />
          <div v-if="related.length" class="related">
            <span class="pn-label">Connected events</span>
            <button v-for="r in related" :key="r.eventId" type="button" class="rel" @click="selected = r.eventId">
              <span class="pn-mono">{{ r.eventId }}</span>
              <span class="pn-who" :style="{ '--who': record?.roster.color(r.speaker) }">{{ record?.roster.short(r.speaker) }}</span>
              <span class="pn-faint">{{ r.kind }}</span>
              <span class="t"><SeatText :text="r.text" :speaker="r.speaker" /></span>
            </button>
          </div>
        </template>
      </div>
    </template>
    <LedgerTable v-else-if="record" :entries="ledger" :roster="record.roster" :criteria="run.criteria" :highlight="selected" :ended="run.isTerminal" @citation="emit('citation', $event)" />
  </div>
</template>

<style scoped>
.explorer {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}

/* A kind on show is a filled pill; one switched off keeps only its outline. */
.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: var(--pn-control-height-sm);
  padding: 0 10px;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-sm);
  background: none;
  color: var(--pn-text-faint);
  font: 500 var(--pn-text-xs) var(--pn-font);
  cursor: pointer;
  transition: background var(--pn-dur-1) var(--pn-ease), color var(--pn-dur-1) var(--pn-ease);
}

.chip .pn-mono {
  font-size: 12px;
  font-weight: 400;
}

.chip.on {
  border-color: transparent;
  background: var(--pn-surface-muted);
  color: var(--pn-text);
}

.chip:hover:not(:disabled) {
  border-color: var(--pn-border-control);
  color: var(--pn-text);
}

.chip:disabled {
  border: 1px dashed var(--pn-border);
  background: none;
  color: var(--pn-text-faint);
  cursor: default;
}

.detail {
  display: flex;
  flex-direction: column;
  gap: 14px;
  max-width: 820px;
  padding: var(--pn-space-4);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.related {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.rel {
  display: grid;
  grid-template-columns: 44px 110px 90px minmax(0, 1fr);
  align-items: baseline;
  gap: 8px;
  padding: 6px;
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  text-align: left;
  font: 400 var(--pn-text-sm) var(--pn-font);
  color: var(--pn-text);
  cursor: pointer;
}

.rel:hover {
  background: var(--pn-surface-muted);
}

.t {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
