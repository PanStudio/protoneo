<script setup lang="ts">
// The disagreement map: every crux the panel left open, each with who holds
// which position. Disagreement is shown, never averaged away (rule 8).
import { useRecord } from '../../../kernel/record/context'
import EventRef from '../../../kernel/record/EventRef.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import type { CruxView } from './model'

defineProps<{ cruxes: readonly CruxView[] }>()
const record = useRecord()

function camps(values: Record<string, number | boolean | null>): { value: number | boolean | null; who: string[] }[] {
  const m = new Map<number | boolean | null, string[]>()
  for (const [pid, v] of Object.entries(values)) m.set(v, [...(m.get(v) ?? []), pid])
  return [...m].map(([value, who]) => ({ value, who })).sort((a, b) => Number(a.value ?? 0) - Number(b.value ?? 0))
}
</script>

<template>
  <section v-if="cruxes.length" class="cruxes" aria-labelledby="crux-h">
    <div class="head">
      <span id="crux-h" class="pn-label signal">Unresolved disagreement</span>
      <span class="pn-faint">{{ cruxes.length }} {{ cruxes.length === 1 ? 'crux' : 'cruxes' }} left open</span>
    </div>
    <article v-for="(c, i) in cruxes" :key="i" class="crux">
      <h3>
        {{ c.title }}
        <span v-if="c.spread !== null" class="pn-mono spread">spread {{ c.spread }}</span>
        <EventRef v-if="c.eventId" :ids="[c.eventId]" :label="c.eventId" />
      </h3>
      <div class="camps">
        <div v-for="(camp, k) in camps(c.values)" :key="k" class="camp">
          <PScoreCell :value="camp.value" size="sm" />
          <span v-for="pid in camp.who" :key="pid" class="who pn-who" :style="{ '--who': record?.roster.color(pid) }">
            {{ record?.roster.short(pid) ?? pid }}
          </span>
        </div>
      </div>
    </article>
    <p class="pn-faint note">Ask the panel why a position holds, or read the debate under Deliberation.</p>
  </section>
</template>

<style scoped>
.cruxes {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 16px;
  border: 1px solid var(--pn-signal);
  background: var(--pn-signal-soft);
}

.head {
  display: flex;
  justify-content: space-between;
  font-size: var(--pn-text-sm);
}

.signal {
  color: var(--pn-signal);
}

.crux {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

h3 {
  font-size: var(--pn-text-md);
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}

.spread {
  font-weight: 400;
  font-size: var(--pn-text-xs);
  color: var(--pn-signal);
}

.camps {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
}

.camp {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--pn-text-sm);
  font-weight: 600;
}

.note {
  font-size: var(--pn-text-xs);
}
</style>
