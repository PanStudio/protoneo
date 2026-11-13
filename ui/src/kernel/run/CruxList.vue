<script setup lang="ts">
// Open disagreements (architecture section 6.3): criteria whose current
// stances spread past the threshold, and claims with open challenges or
// corrections. Below them, the open items each participant still owes a
// response to.
import { computed } from 'vue'
import { formatValue, type Criterion, type Crux, type LedgerEntry, type LedgerSnapshot } from './adapters'
import { spreadWords } from '../record/spread'
import type { Roster } from './display'

const props = defineProps<{
  snapshot: LedgerSnapshot | null
  criteria: readonly Criterion[]
  roster: Roster
  eventsById: Readonly<Record<string, LedgerEntry>>
  unavailable?: string | null
}>()
const emit = defineEmits<{ 'select-event': [eventId: string] }>()

const titles = computed(() => new Map(props.criteria.map((c) => [c.criterionId, c.title])))
const cruxes = computed(() => props.snapshot?.cruxes ?? [])
const openItems = computed(() =>
  Object.entries(props.snapshot?.openItems ?? {})
    .filter(([, ids]) => ids.length > 0)
    .map(([participantId, ids]) => ({ participantId, ids })),
)

function stancesOn(crux: Crux): { participantId: string; value: string; raw: unknown }[] {
  if (!crux.criterionId) return []
  return Object.entries(props.snapshot?.stances ?? {})
    .filter(([, byCriterion]) => crux.criterionId! in byCriterion)
    .map(([participantId, byCriterion]) => ({ participantId, value: formatValue(byCriterion[crux.criterionId!]!.value), raw: byCriterion[crux.criterionId!]!.value }))
}

/** Points apart on the scale, the same words the record uses; the server's normalized spread only ranks. */
function spread(crux: Crux): string | null {
  return spreadWords(stancesOn(crux).map((s) => s.raw))
}

function summary(eventId: string): string {
  const event = props.eventsById[eventId]
  if (!event) return eventId
  const text = event.text.length > 140 ? `${event.text.slice(0, 140)}…` : event.text
  return `${props.roster.label(event.speaker)}, ${event.kind}: ${text}`
}
</script>

<template>
  <section class="pn-panel" aria-labelledby="cruxes-heading">
    <h2 id="cruxes-heading">Open disagreements</h2>
    <p v-if="unavailable" class="pn-muted">Ledger state is not available: {{ unavailable }}</p>
    <p v-else-if="!snapshot" class="pn-muted">Loading ledger state.</p>
    <p v-else-if="cruxes.length === 0" class="pn-muted">No open disagreements.</p>

    <ul v-if="cruxes.length > 0" class="cruxes">
      <li v-for="(crux, i) in cruxes" :key="i" class="crux">
        <template v-if="crux.kind === 'criterion'">
          <div class="head">
            <span class="kind"><i class="diamond" aria-hidden="true" />Score</span>
            <strong>{{ titles.get(crux.criterionId ?? '') ?? crux.criterionId }}</strong>
            <span v-if="spread(crux)" class="spread pn-num">{{ spread(crux) }}</span>
          </div>
          <ul class="stances">
            <li v-for="s in stancesOn(crux)" :key="s.participantId" :class="{ extreme: crux.extremes.includes(s.participantId) }">
              <span class="pn-dot" :style="{ background: roster.color(s.participantId) }" />
              {{ roster.label(s.participantId) }} <strong>{{ s.value }}</strong>
            </li>
          </ul>
        </template>
        <template v-else>
          <div class="head">
            <span class="kind"><i class="diamond" aria-hidden="true" />Claim</span>
            <button v-if="crux.eventId" type="button" class="event-link" @click="emit('select-event', crux.eventId)">
              {{ summary(crux.eventId) }}
            </button>
          </div>
          <ul v-if="crux.openItems.length > 0" class="items">
            <li v-for="id in crux.openItems" :key="id">
              <button type="button" class="event-link" @click="emit('select-event', id)">{{ summary(id) }}</button>
            </li>
          </ul>
        </template>
      </li>
    </ul>

    <template v-if="openItems.length > 0">
      <h3>Awaiting a response</h3>
      <ul class="owed">
        <li v-for="row in openItems" :key="row.participantId">
          <div class="head">
            <span class="pn-dot" :style="{ background: roster.color(row.participantId) }" />
            <strong>{{ roster.label(row.participantId) }}</strong>
            <span class="pn-badge">{{ row.ids.length }} open</span>
          </div>
          <ul class="items">
            <li v-for="id in row.ids" :key="id">
              <button type="button" class="event-link" @click="emit('select-event', id)">{{ summary(id) }}</button>
            </li>
          </ul>
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
.kind {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.diamond {
  width: 7px;
  height: 7px;
  background: var(--pn-signal);
  transform: rotate(45deg);
}

h3 {
  font-size: 13px;
  font-weight: 600;
}

.cruxes,
.owed,
.stances,
.items {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.crux,
.owed > li {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

.spread {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.stances {
  gap: 2px;
  font-size: 13px;
}

.stances li {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-text-muted);
}

.stances li.extreme {
  color: var(--pn-text);
}

.items {
  gap: 2px;
  padding-left: var(--pn-space-3);
}

.event-link {
  font: inherit;
  font-size: 13px;
  text-align: left;
  border: 0;
  padding: 0;
  background: none;
  color: var(--pn-text);
  cursor: pointer;
}

.event-link:hover {
  color: var(--pn-accent);
  text-decoration: underline;
}
</style>
