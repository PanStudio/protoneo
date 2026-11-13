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
    }
  }),
)
</script>

<template>
  <div class="decisions">
    <section v-for="r in rows" :key="r.cid" class="dec pn-card" :class="{ split: r.split }">
      <span class="pn-label">{{ r.title }}</span>
      <p class="value">
        <b>{{ shown(r.value, r.cid).head }}</b>
        <span v-if="shown(r.value, r.cid).label">{{ shown(r.value, r.cid).label }}</span>
      </p>
      <p class="pn-faint how">
        {{ r.status === 'decided' ? `Decided by ${r.method}` : r.status || 'Not decided' }}
        <template v-if="r.eventId"> · <EventRef :ids="[r.eventId]" :label="r.eventId" /></template>
      </p>
      <ul class="seats" :aria-label="`${r.title} by assessor`">
        <li v-for="s in r.seats" :key="s.pid">
          <PScoreCell :value="s.value" size="sm" />
          <span class="pn-who" :style="{ '--who': roster.color(s.pid) }">{{ roster.short(s.pid) }}</span>
        </li>
      </ul>
      <p v-if="r.split" class="splitnote">
        <span class="diamond" aria-hidden="true" />
        <span><b class="pn-num">Split {{ r.tally }}.</b> The outcome follows the {{ r.method || 'decision rule' }}.</span>
      </p>
    </section>
  </div>
</template>

<style scoped>
.decisions {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr));
  gap: var(--pn-space-3);
}

.dec {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: var(--pn-space-4) var(--pn-space-5);
  overflow: hidden;
}

/* A split is a disagreement, so the card carries the crux edge. */
.dec.split::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: var(--pn-signal);
}

.value {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 10px;
  margin: 2px 0 0;
  font-size: var(--pn-text-lg);
  font-weight: 500;
  line-height: 1.25;
}

.value b {
  font-size: var(--pn-text-xl);
  font-weight: 600;
  letter-spacing: -0.02em;
}

.how {
  margin: 0;
  font-size: var(--pn-text-xs);
}

.seats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin: var(--pn-space-2) 0 0;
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

.splitnote {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: var(--pn-space-1) 0 0;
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
