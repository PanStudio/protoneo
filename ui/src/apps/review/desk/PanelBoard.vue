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
import { boardSeats, criterionStrips, seatRows } from './board'

const props = defineProps<{ run: RunStore }>()

const who = computed(() => roster(props.run.participants))
const seats = computed(() => seatRows(boardSeats(props.run.participants), Object.values(props.run.feed.turns), props.run.ledger))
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
    <section class="scores" aria-labelledby="scores-h">
      <h3 id="scores-h" class="pn-label">Scores by criterion</h3>
      <p v-if="!strips.length" class="pn-faint">No seat has scored yet.</p>
      <div v-else class="strips">
        <div v-for="c in strips" :key="c.criterionId" :class="['strip', 'pn-card', { wide: (c.spread ?? 0) >= 2 }]">
          <div class="strip-head">
            <span class="title">{{ c.title }}</span>
            <span v-if="c.spread !== null" class="pn-num spread"><i v-if="(c.spread ?? 0) >= 2" class="diamond" aria-hidden="true" />spread {{ c.spread }}</span>
          </div>
          <PScoreStrip :min="c.min" :max="c.max" :values="c.values" :median="c.median" :label="`${c.title}: each seat`" />
        </div>
      </div>
    </section>

    <section v-if="note" class="concluded" aria-labelledby="concl-h">
      <h3 id="concl-h" class="pn-label">What the panel concluded</h3>
      <div class="lede pn-own--panel"><RecordProse :text="note.text" /></div>
      <SynthesisView v-if="synthesis" :synthesis="synthesis" />
    </section>

    <section class="seats" aria-labelledby="seats-h">
      <h3 id="seats-h" class="pn-label">Seats <span class="pn-num">{{ seats.length }}</span></h3>
      <p v-if="strips.length" class="key">Scores, left to right: {{ strips.map((c) => c.title).join(' · ') }}</p>
      <ul>
        <li v-for="s in seats" :key="s.id" class="seat pn-card">
          <header class="seat-head">
            <span class="dot" :style="{ background: who.color(s.id) }" aria-hidden="true" />
            <b>{{ s.role }}</b>
            <span class="cells" :aria-label="`${s.role}: scores`">
              <PScoreCell v-for="c in strips" :key="c.criterionId" size="sm" :value="cell(s.id, c.criterionId)" :min="c.min" :max="c.max" :title="`${s.role} on ${c.title}`" />
            </span>
          </header>
          <p class="facts">
            <span class="pn-mono model">{{ s.model ?? 'model not recorded' }}</span>
            <span class="pn-num">{{ s.turns }} turns · {{ formatTokens(s.tokens) }} tokens</span>
          </p>
          <p :class="['quotes', { miss: s.quotes.unmatched > 0 }]">{{ s.quotes.text }}</p>
          <div v-if="s.cites.length" class="cites">
            <PCite v-for="q in s.cites" :key="q.eventId + q.citation.spanId" :quote="q.citation.quote" :status="q.citation.status" :citation="q.citation" :numbers="q.numbers" :lines="2" />
          </div>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
/* Scores across the top, then the panel's conclusion as a document beside the
   seats that wrote it. */
.board {
  display: grid;
  grid-template-columns: minmax(0, 6fr) minmax(320px, 5fr);
  grid-template-areas: 'scores scores' 'concluded seats';
  align-items: start;
  gap: var(--pn-space-6) var(--pn-space-7);
  max-width: 1500px;
  margin-inline: auto;
}

@media (max-width: 1100px) {
  .board {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas: 'scores' 'concluded' 'seats';
  }
}

h3 {
  margin: 0 0 var(--pn-space-3);
  color: var(--pn-text-muted);
}

.seats {
  grid-area: seats;
}

/* The seat cells carry no names of their own; this line says which criterion each one is. */
.key {
  margin: calc(-1 * var(--pn-space-2)) 0 var(--pn-space-3);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

.scores {
  grid-area: scores;
}

.concluded {
  grid-area: concluded;
  min-width: 0;
}

ul {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.seat {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 14px var(--pn-space-4) var(--pn-space-4);
  font-size: var(--pn-text-sm);
}

.seat-head {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.seat-head b {
  flex: 1;
  min-width: 0;
  font-weight: 600;
  font-size: var(--pn-text-md);
  letter-spacing: -0.01em;
}

.dot {
  flex: none;
  width: 9px;
  height: 9px;
  border-radius: 50%;
}

.facts {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--pn-space-3);
  margin: 0;
  color: var(--pn-text-faint);
  font-size: 12.5px;
}

.model {
  font-size: 12px;
  color: var(--pn-text-muted);
}

.cells {
  display: flex;
  gap: 2px;
}

.quotes {
  margin: 4px 0 0;
  padding-top: 10px;
  border-top: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
  font-size: 13px;
}

.quotes.miss {
  color: var(--pn-text);
  font-weight: 550;
}

.cites {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 4px;
}

.strips {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: var(--pn-space-3);
}

.strip {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: 14px var(--pn-space-4) var(--pn-space-4);
  font-size: var(--pn-text-sm);
}

.strip.wide {
  border-color: color-mix(in oklch, var(--pn-signal) 45%, var(--pn-border));
}

.strip-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-3);
}

.title {
  font-weight: 550;
}

.spread {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-text-faint);
  font-size: 12.5px;
  white-space: nowrap;
}

.wide .spread {
  color: var(--pn-text);
  font-weight: 550;
}

.diamond {
  width: 7px;
  height: 7px;
  background: var(--pn-signal);
  transform: rotate(45deg);
}

.lede {
  margin-bottom: var(--pn-space-6);
  color: var(--pn-text);
  max-width: var(--pn-read-measure);
}

.lede :deep(p) {
  margin: 0 0 var(--pn-space-2);
}
</style>
