<script setup lang="ts">
// The disagreement map: every crux the panel left open, each with who holds
// which position. Disagreement is shown, never averaged away (rule 8).
import { useRecord } from '../../../kernel/record/context'
import EventRef from '../../../kernel/record/EventRef.vue'
import { spreadWords } from '../../../kernel/record/spread'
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
    <div class="pn-section-head">
      <div>
        <h2 id="crux-h">Unresolved disagreement</h2>
        <p>{{ cruxes.length }} {{ cruxes.length === 1 ? 'crux' : 'cruxes' }} left open</p>
      </div>
    </div>
    <article v-for="(c, i) in cruxes" :key="i" class="crux">
      <h3>
        <span class="diamond" aria-hidden="true" />
        {{ c.title }}
        <span v-if="spreadWords(Object.values(c.values))" class="pn-num spread">{{ spreadWords(Object.values(c.values)) }}</span>
        <EventRef v-if="c.eventId" :ids="[c.eventId]" :label="c.eventId" />
      </h3>
      <div class="camps">
        <div v-for="(camp, k) in camps(c.values)" :key="k" class="camp">
          <PScoreCell :value="camp.value" size="sm" />
          <span v-for="pid in camp.who" :key="pid" class="pn-who" :style="{ '--who': record?.roster.color(pid) }">
            {{ record?.roster.short(pid) ?? pid }}
          </span>
        </div>
      </div>
    </article>
    <p class="note">Ask the panel why a position holds, or read the debate under Record.</p>
  </section>
</template>

<style scoped>
.cruxes {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

/* The same card a crux gets on the Panel tab: a signal edge, the words in ink. */
.crux {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px var(--pn-space-4) 14px calc(var(--pn-space-4) + 3px);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  overflow: hidden;
}

.crux::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: var(--pn-signal);
}

h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: var(--pn-text-md);
  font-weight: 550;
}

.diamond {
  width: 8px;
  height: 8px;
  rotate: 45deg;
  background: var(--pn-signal);
}

.spread {
  font-weight: 400;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.camps {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 24px;
}

.camp {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-sm);
}

.note {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}
</style>
