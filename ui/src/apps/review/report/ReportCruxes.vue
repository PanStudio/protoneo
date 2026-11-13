<script setup lang="ts">
// Where the panel split: every crux it left open, each with who holds which
// position, side by side. Disagreement is shown, never averaged away (rule 8);
// the vermilion is the diamond alone, so the list reads calm.
import { reactive } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import EventRef from '../../../kernel/record/EventRef.vue'
import { spreadWords } from '../../../kernel/record/spread'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import type { CruxView } from './model'

defineProps<{ cruxes: readonly CruxView[] }>()
const record = useRecord()
// A claim crux is the claim's whole sentence; past a few lines it folds.
const LONG = 220
const shown = reactive(new Set<number>())
const toggle = (i: number) => (shown.has(i) ? shown.delete(i) : shown.add(i))

function camps(values: Record<string, number | boolean | null>): { value: number | boolean | null; who: string[] }[] {
  const m = new Map<number | boolean | null, string[]>()
  for (const [pid, v] of Object.entries(values)) m.set(v, [...(m.get(v) ?? []), pid])
  return [...m].map(([value, who]) => ({ value, who })).sort((a, b) => Number(a.value ?? 0) - Number(b.value ?? 0))
}
</script>

<template>
  <section v-if="cruxes.length" id="rep-split" class="cruxes" aria-labelledby="crux-h">
    <header class="head">
      <h2 id="crux-h">Where the panel split</h2>
      <p>{{ cruxes.length }} {{ cruxes.length === 1 ? 'question stays' : 'questions stay' }} open. The positions sit side by side, never averaged.</p>
    </header>
    <ol class="list">
      <li v-for="(c, i) in cruxes" :key="i" class="crux">
        <p class="t">
          <span class="diamond" aria-hidden="true" />
          <span :class="['title', { clamp: c.title.length > LONG && !shown.has(i) }]">{{ c.title }}</span>
          <span v-if="spreadWords(Object.values(c.values))" class="pn-num spread">{{ spreadWords(Object.values(c.values)) }}</span>
          <EventRef v-if="c.eventId" :ids="[c.eventId]" :label="c.eventId" />
        </p>
        <button v-if="c.title.length > LONG" type="button" class="more" :aria-expanded="shown.has(i)" @click="toggle(i)">{{ shown.has(i) ? 'Show less' : 'Read all' }}</button>
        <div v-if="Object.keys(c.values).length" class="camps">
          <div v-for="(camp, k) in camps(c.values)" :key="k" class="camp">
            <PScoreCell :value="camp.value" size="sm" />
            <span class="who">
              <span v-for="pid in camp.who" :key="pid" class="pn-who" :style="{ '--who': record?.roster.color(pid) }">
                {{ record?.roster.short(pid) ?? pid }}
              </span>
            </span>
          </div>
        </div>
      </li>
    </ol>
    <p class="note">Ask the panel why a position holds, or read the debate under Record.</p>
  </section>
</template>

<style scoped>
.cruxes {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  scroll-margin-top: var(--pn-space-4);
}

.head {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

h2 {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-xl);
  font-weight: 500;
  letter-spacing: -0.01em;
  line-height: 1.2;
}

.head p {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  border-top: 1px solid var(--pn-border);
  container-type: inline-size;
}

/* A row per crux: the question on the left, the camps beside it on a wide pane. */
.crux {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 8px var(--pn-space-5);
  padding: 12px 0;
  border-bottom: 1px solid var(--pn-border);
}

.t {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 10px;
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-read);
  line-height: 1.4;
}

.diamond {
  flex: none;
  width: 8px;
  height: 8px;
  rotate: 45deg;
  background: var(--pn-signal);
  translate: 0 -2px;
}

.title {
  flex: 1 1 18ch;
  min-width: 0;
}

.title.clamp {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  overflow: hidden;
}

.more {
  grid-column: 1;
  justify-self: start;
  margin: -4px 0 0 18px;
  padding: 2px 0;
  border: 0;
  background: none;
  font-size: var(--pn-text-sm);
  color: var(--pn-accent);
  cursor: pointer;
}

.more:hover {
  text-decoration: underline;
}

.spread {
  font-family: var(--pn-font);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.camps {
  grid-area: 1 / 2 / span 2;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.camp {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-sm);
}

.who {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 10px;
}

.note {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

@container (max-width: 560px) {
  .crux {
    grid-template-columns: minmax(0, 1fr);
  }

  .camps {
    grid-area: auto;
    flex-flow: row wrap;
    gap: 6px 20px;
    padding-left: 18px;
  }
}
</style>
