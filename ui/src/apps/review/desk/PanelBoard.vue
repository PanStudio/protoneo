<script setup lang="ts">
// The Panel tab once the panel has spoken: who sat (model, turns, how their
// quotes checked out), where every seat scores each criterion, and what the
// synthesizer concluded, in prose with event chips.
import { computed } from 'vue'
import PCite from '../../../kernel/record/PCite.vue'
import RecordProse from '../../../kernel/record/RecordProse.vue'
import SynthesisView from '../../../kernel/record/SynthesisView.vue'
import { readSynthesis } from '../../../kernel/record/synthesis'
import { roster } from '../../../kernel/run/display'
import type { RunStore } from '../../../kernel/stores/run'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import PScoreStrip from '../../../kernel/ui/PScoreStrip.vue'
import { formatTokens } from '../../../kernel/ui/status'
import { panelSeats } from '../chair/model'
import { criterionStrips, seatRows } from './board'

const props = defineProps<{ run: RunStore }>()

const who = computed(() => roster(props.run.participants))
const seats = computed(() => seatRows(panelSeats(props.run.participants), Object.values(props.run.feed.turns), props.run.ledger))
const strips = computed(() => criterionStrips(props.run.criteria, props.run.snapshot, who.value))
const note = computed(() => [...props.run.ledger].reverse().find((e) => e.kind === 'note' && e.tags.includes('synthesis')) ?? null)
const synthesis = computed(() => readSynthesis(note.value?.ext))

function cell(seat: string, criterionId: string): number | null {
  const v = props.run.snapshot?.stances[seat]?.[criterionId]?.value
  return typeof v === 'number' ? v : null
}
</script>

<template>
  <div class="board">
    <section class="seats" aria-labelledby="seats-h">
      <h3 id="seats-h" class="pn-label">Seats <span class="pn-num">{{ seats.length }}</span></h3>
      <ul>
        <li v-for="s in seats" :key="s.id" class="seat">
          <span class="dot" :style="{ background: who.color(s.id) }" aria-hidden="true" />
          <div class="who">
            <b>{{ s.role }}</b>
            <span class="pn-mono model">{{ s.model ?? 'model not recorded' }}</span>
            <span class="pn-num pn-faint">{{ s.turns }} turns · {{ formatTokens(s.tokens) }} tokens</span>
          </div>
          <span class="cells" :aria-label="`${s.role}: scores`">
            <PScoreCell v-for="c in strips" :key="c.criterionId" size="sm" :value="cell(s.id, c.criterionId)" :min="c.min" :max="c.max" :title="`${s.role} on ${c.title}`" />
          </span>
          <p :class="['quotes', { miss: s.quotes.unmatched > 0 }]">{{ s.quotes.text }}</p>
          <div v-if="s.cites.length" class="cites">
            <PCite v-for="q in s.cites" :key="q.eventId + q.citation.spanId" :quote="q.citation.quote" :status="q.citation.status" :citation="q.citation" :numbers="q.numbers" :lines="1" />
          </div>
        </li>
      </ul>
    </section>

    <section class="scores" aria-labelledby="scores-h">
      <h3 id="scores-h" class="pn-label">Scores by criterion</h3>
      <p v-if="!strips.length" class="pn-faint">No seat has scored yet.</p>
      <div v-for="c in strips" :key="c.criterionId" class="strip">
        <span class="title">{{ c.title }}</span>
        <PScoreStrip :min="c.min" :max="c.max" :values="c.values" :median="c.median" :label="`${c.title}: each seat`" />
        <span class="pn-num spread" :class="{ wide: (c.spread ?? 0) >= 2 }">{{ c.spread === null ? '' : `spread ${c.spread}` }}</span>
      </div>
    </section>

    <section v-if="note" class="concluded" aria-labelledby="concl-h">
      <h3 id="concl-h" class="pn-label">What the panel concluded</h3>
      <div class="lede"><RecordProse :text="note.text" /></div>
      <SynthesisView v-if="synthesis" :synthesis="synthesis" />
    </section>
  </div>
</template>

<style scoped>
.board {
  display: grid;
  grid-template-columns: minmax(0, 5fr) minmax(0, 6fr);
  grid-template-areas: 'seats concluded' 'scores concluded';
  align-items: start;
  gap: var(--pn-space-5) var(--pn-space-6);
}

@media (max-width: 1100px) {
  .board {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas: 'concluded' 'seats' 'scores';
  }
}

h3 {
  margin: 0 0 var(--pn-space-2);
  color: var(--pn-text-muted);
}

.seats {
  grid-area: seats;
}

.scores {
  grid-area: scores;
}

.concluded {
  grid-area: concluded;
  padding-left: var(--pn-space-5);
  border-left: 1px solid var(--pn-border);
}

@media (max-width: 1100px) {
  .concluded {
    padding-left: 0;
    border-left: 0;
  }
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.seat {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr) auto;
  gap: 4px var(--pn-space-2);
  padding: var(--pn-space-2) 0;
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.dot {
  width: 10px;
  height: 10px;
  margin-top: 5px;
  border-radius: 50%;
}

.who {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-2);
  min-width: 0;
}

.model {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.who .pn-num {
  font-size: var(--pn-text-xs);
}

.cells {
  display: flex;
  gap: 2px;
}

.quotes,
.cites {
  grid-column: 2 / -1;
  margin: 0;
}

.quotes {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.quotes.miss {
  color: var(--pn-text);
  font-weight: 600;
}

.cites {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

.strip {
  display: grid;
  grid-template-columns: minmax(8rem, 12rem) minmax(0, 1fr) 4.5rem;
  align-items: center;
  gap: var(--pn-space-3);
  padding: var(--pn-space-2) 0;
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.spread {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  text-align: right;
}

.spread.wide {
  color: var(--pn-text);
  text-decoration: underline 2px var(--pn-signal);
  text-underline-offset: 3px;
}

.lede {
  margin-bottom: var(--pn-space-4);
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  line-height: 1.6;
  max-width: var(--pn-read-measure);
}

.lede :deep(p) {
  margin: 0 0 var(--pn-space-2);
}
</style>
