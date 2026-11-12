<script setup lang="ts">
// The two decisions of an ADR review, copied from the ledger (rule 7): which
// option the evidence favors and whether the record supports its own choice,
// each with every assessor's final position so a split stays visible.
import { computed } from 'vue'
import EventRef from '../../kernel/record/EventRef.vue'
import type { Roster } from '../../kernel/run/display'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import { CHOICE, SUPPORTED } from './api'

const props = defineProps<{ structured: Record<string, unknown>; labels: Readonly<Record<string, string>>; roster: Roster }>()

type Json = Record<string, unknown>
const obj = (v: unknown): Json => (typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Json) : {})

function shown(value: unknown, cid: string): string {
  if (value === null || value === undefined) return 'Undecided'
  if (cid === SUPPORTED) return value === true ? 'Yes' : value === false ? 'No' : String(value)
  const id = String(value)
  return props.labels[id] ? `${id}: ${props.labels[id]}` : id
}

const rows = computed(() =>
  [CHOICE, SUPPORTED].map((cid) => {
    const d = obj(obj(props.structured.decisions)[cid])
    const dist = obj(obj(props.structured.distributions)[cid])
    const values = Object.values(dist).map(String)
    return {
      cid,
      title: typeof d.title === 'string' ? d.title : cid,
      value: d.value ?? null,
      method: typeof d.method === 'string' ? d.method : '',
      status: typeof d.status === 'string' ? d.status : '',
      eventId: typeof d.event_id === 'string' ? d.event_id : null,
      seats: Object.entries(dist).map(([pid, v]) => ({ pid, value: typeof v === 'boolean' ? v : v === null || v === undefined ? null : String(v) })),
      split: new Set(values).size > 1,
    }
  }),
)
</script>

<template>
  <div class="decisions">
    <section v-for="r in rows" :key="r.cid" class="dec" :class="{ split: r.split }">
      <span class="pn-label">{{ r.title }}</span>
      <p class="value">{{ shown(r.value, r.cid) }}</p>
      <p class="pn-faint how">
        {{ r.status === 'decided' ? `Decided by ${r.method}` : r.status || 'Not decided' }}
        <template v-if="r.eventId"> · <EventRef :ids="[r.eventId]" :label="r.eventId" /></template>
      </p>
      <ul class="seats" :aria-label="`${r.title} by assessor`">
        <li v-for="s in r.seats" :key="s.pid">
          <PScoreCell :value="s.value" size="sm" />
          <span class="dot" :style="{ background: roster.color(s.pid) }" aria-hidden="true" />
          <span>{{ roster.short(s.pid) }}</span>
        </li>
      </ul>
      <p v-if="r.split" class="splitnote">The assessors split; the outcome follows the {{ r.method || 'decision rule' }}.</p>
    </section>
  </div>
</template>

<style scoped>
.decisions {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: var(--pn-space-4);
}

.dec {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: var(--pn-space-4);
  border: 1px solid var(--pn-border);
  border-top: var(--pn-rule-section) solid var(--pn-text);
  background: var(--pn-surface);
}

.dec.split {
  border-top-width: 3px;
  border-top-color: var(--pn-signal);
}

.value {
  margin: 0;
  font-size: var(--pn-text-xl);
  font-weight: 600;
}

.how {
  margin: 0;
  font-size: var(--pn-text-xs);
}

.seats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin: 6px 0 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-xs);
}

.seats li {
  display: flex;
  align-items: center;
  gap: 6px;
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex: none;
}

.splitnote {
  margin: var(--pn-space-1) 0 0;
  padding-left: var(--pn-space-2);
  border-left: 3px solid var(--pn-signal);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}
</style>
