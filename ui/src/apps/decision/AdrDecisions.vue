<script setup lang="ts">
// The two decisions of an ADR review, copied from the ledger (rule 7): which
// option the evidence favors and whether the record supports its own choice,
// each with every assessor's final position so a split stays visible. They
// are the panel's proposals, in pencil; the decision itself stays the human's.
import { computed } from 'vue'
import EventRef from '../../kernel/record/EventRef.vue'
import type { Roster } from '../../kernel/run/display'
import type { ConfidenceLevel } from '../../kernel/ui/PConfidence.vue'
import PExchange from '../../kernel/ui/PExchange.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import { CHOICE, SUPPORTED } from './api'

const props = defineProps<{ structured: Record<string, unknown>; labels: Readonly<Record<string, string>>; roster: Roster }>()

type Json = Record<string, unknown>
const obj = (v: unknown): Json => (typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Json) : {})

/** The outcome as a short head and, for an option, its label beside it. */
function shown(value: unknown, cid: string): { head: string; label: string } {
  if (value === null || value === undefined) return { head: 'Undecided', label: '' }
  if (cid === SUPPORTED) return { head: value === true ? 'Yes' : value === false ? 'No' : String(value), label: '' }
  return { head: String(value), label: props.labels[String(value)] ?? '' }
}

/** "2 to 1" for a split, largest camp first. */
function tally(values: readonly string[]): string {
  const counts = new Map<string, number>()
  for (const v of values) counts.set(v, (counts.get(v) ?? 0) + 1)
  return [...counts.values()].sort((a, b) => b - a).join(' to ')
}

/** How far the seats agree, as the exchange's certainty: all, most, or barely. */
function agreement(values: readonly string[]): { level: ConfidenceLevel; label: string } | null {
  if (!values.length) return null
  const counts = new Map<string, number>()
  for (const v of values) counts.set(v, (counts.get(v) ?? 0) + 1)
  const top = Math.max(...counts.values()) / values.length
  if (top === 1) return { level: 'high', label: 'All seats agree' }
  return { level: top >= 0.7 ? 'medium' : 'low', label: `Seats split ${tally(values)}` }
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
      tally: tally(values),
      agree: agreement(values),
    }
  }),
)
</script>

<template>
  <div class="decisions">
    <PExchange
      v-for="r in rows" :key="r.cid" kind="Proposal" who="The panel" :cost="`${r.seats.length} seats`" :title="r.title" :lines="0"
      :level="r.agree?.level ?? null" :confidence-label="r.agree?.label" :class="['dec', { split: r.split }]"
    >
      <template v-if="r.eventId" #aside><EventRef :ids="[r.eventId]" :label="r.eventId" /></template>
      <p class="value">
        <b>{{ shown(r.value, r.cid).head }}</b>
        <span v-if="shown(r.value, r.cid).label" class="label">{{ shown(r.value, r.cid).label }}</span>
      </p>
      <p class="how">{{ r.status === 'decided' ? `Decided by ${r.method}` : r.status || 'Not decided' }}</p>
      <ul class="seats" :aria-label="`${r.title} by assessor`">
        <li v-for="s in r.seats" :key="s.pid">
          <PScoreCell :value="s.value" size="sm" />
          <span class="pn-who" :style="{ '--who': roster.color(s.pid) }">{{ roster.short(s.pid) }}</span>
        </li>
      </ul>
      <template v-if="r.split" #note>
        <p class="splitnote">
          <span class="diamond" aria-hidden="true" />
          <span><b class="pn-num">Split {{ r.tally }}.</b> The outcome follows the {{ r.method || 'decision rule' }}.</span>
        </p>
      </template>
    </PExchange>
  </div>
</template>

<style scoped>
.decisions {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr));
  gap: var(--pn-space-4);
}

.value {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 10px;
  margin: 0;
  font-size: var(--pn-text-lg);
  font-weight: 500;
  line-height: 1.25;
}

.value b {
  font-size: var(--pn-text-xl);
  font-weight: 600;
  letter-spacing: -0.02em;
}

/* The option's name is the record's words. */
.label {
  font-family: var(--pn-font-source);
}

.how {
  margin: 2px 0 0;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.seats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin: var(--pn-space-3) 0 0;
  padding: var(--pn-space-3) 0 0;
  border-top: 1px solid var(--pn-border);
  list-style: none;
  font-size: var(--pn-text-sm);
}

.seats li {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* A split is a disagreement: the signal mark, the words in ink. */
.splitnote {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.splitnote b {
  color: var(--pn-text);
  font-weight: 550;
}

.diamond {
  flex: none;
  width: 8px;
  height: 8px;
  rotate: 45deg;
  background: var(--pn-signal);
}
</style>
