<script setup lang="ts">
// One crux (spec 08, section 6): the diamond and its spread, the question in
// ink, the seats as camps on the scale, the two sides with one reason and one
// quote each, and what would settle it. The state changes the frame only:
// open, on the agenda (accent), settled in debate (ink), left open (dashed).
import { computed } from 'vue'
import EventRef from '../../../kernel/record/EventRef.vue'
import PCite from '../../../kernel/record/PCite.vue'
import type { Roster } from '../../../kernel/run/display'
import MarkGlyph from '../../../kernel/source/MarkGlyph.vue'
import PScoreStrip from '../../../kernel/ui/PScoreStrip.vue'
import type { CruxView } from './crux'
import type { DeskCrux } from './layers'

const props = defineProps<{ crux: DeskCrux; view: CruxView; index: number; who: Roster | null }>()
const emit = defineEmits<{ span: [spanId: string] }>()

const STATES = { open: 'Open', agenda: 'On the agenda', settled: 'Settled in debate', left: 'Left open' } as const
const glyph = { id: '', spanId: '', layer: 'cruxes', shape: 'diamond' as const, color: 'var(--pn-signal)', label: '' }
const head = computed(() => `${props.view.state === 'settled' ? 'Crux' : 'Open crux'} ${props.index}`)
// The question leads in ink; the synthesizer's account of it follows, quieter.
const question = computed(() => {
  const m = /^(.+?[?.])\s+(.+)$/s.exec(props.crux.text)
  return m ? { lead: m[1]!, rest: m[2]! } : { lead: props.crux.text, rest: '' }
})
const columns = computed(() => [
  { title: props.view.sides[0], items: props.view.holds },
  { title: props.view.sides[1], items: props.view.disputes },
])
</script>

<template>
  <article :class="['crux', `is-${view.state}`]" :aria-label="`${head} · ${STATES[view.state]}`">
    <header class="head">
      <MarkGlyph :mark="{ ...glyph, hollow: view.state === 'settled' }" />
      <b>{{ head }}</b>
      <span v-if="view.spread !== null" class="pn-num spread" :class="{ wide: view.spread >= 2 }">spread {{ view.spread }}</span>
      <span class="state pn-label">{{ STATES[view.state] }}</span>
    </header>
    <p class="question">{{ question.lead }}</p>
    <details v-if="question.rest" class="more">
      <summary>{{ question.rest.slice(0, 90) }}…</summary>
      <p>{{ question.rest }}</p>
    </details>
    <PScoreStrip v-if="view.values.length > 1" :min="view.min" :max="view.max" :values="view.values" :median="view.median" label="Where each seat stands" />
    <div v-if="view.holds.length || view.disputes.length" class="sides">
      <section v-for="col in columns" :key="col.title" class="side">
        <h4 class="pn-label">{{ col.title }}</h4>
        <p v-if="!col.items.length" class="pn-faint none">No seat.</p>
        <ul>
          <li v-for="s in col.items" :key="s.eventId">
            <p class="reason">
              <span class="dot" :style="{ background: who?.color(s.speaker) }" aria-hidden="true" />
              <b>{{ who?.short(s.speaker) ?? s.speaker }}</b> {{ s.text }}
            </p>
            <PCite v-if="s.citation" :quote="s.citation.quote" :status="s.citation.status" :citation="s.citation" :numbers="s.numbers" :lines="1" />
          </li>
        </ul>
      </section>
    </div>
    <p v-if="crux.settle" class="settle"><span class="pn-label">What would settle it</span> {{ crux.settle }}</p>
    <footer class="foot">
      <EventRef v-if="view.movedBy" :ids="[view.movedBy]" label="Who moved" />
      <button v-if="crux.spanIds.length" type="button" class="go" @click="emit('span', crux.spanIds[0]!)">
        {{ crux.spanIds.length === 1 ? 'Show the passage' : `Show the first of ${crux.spanIds.length} passages` }}
      </button>
      <span v-else class="pn-faint">No passage is cited for it yet.</span>
    </footer>
  </article>
</template>

<style scoped>
/* A crux is the one place vermilion leads: a card with a signal edge, the
   question as its headline, the two camps side by side, then what would settle it. */
.crux {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: 14px var(--pn-space-4) var(--pn-space-3) calc(var(--pn-space-4) + 3px);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  font-size: var(--pn-text-sm);
  min-width: 0;
  overflow: hidden;
  container-type: inline-size;
}

.crux::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: var(--pn-signal);
}

.crux.is-agenda::before {
  background: var(--pn-accent);
}

.crux.is-agenda {
  border-color: color-mix(in oklch, var(--pn-accent) 50%, var(--pn-border));
}

.crux.is-settled::before {
  background: var(--pn-own-you);
}

.crux.is-left::before {
  background: repeating-linear-gradient(180deg, var(--pn-signal) 0 5px, transparent 5px 9px);
}

.head {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: 13px;
}

.head b {
  font-weight: 600;
}

.spread {
  color: var(--pn-text-faint);
}

.spread.wide {
  padding: 0 6px;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-signal-soft);
  color: var(--pn-text);
  font-weight: 550;
}

.state {
  margin-left: auto;
  padding: 1px 8px;
  border-radius: var(--pn-radius-pill);
  background: var(--pn-surface-muted);
  color: var(--pn-text-muted);
  font-size: 12px;
}

.question {
  margin: 0;
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  font-weight: 550;
  line-height: 1.38;
  letter-spacing: -0.008em;
  overflow-wrap: anywhere;
  text-wrap: pretty;
}

.more {
  color: var(--pn-text-muted);
}

.more summary {
  cursor: pointer;
}

.more[open] summary {
  display: none;
}

.more p {
  margin: 0;
}

.sides {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--pn-space-4);
}

@container (max-width: 420px) {
  .sides {
    grid-template-columns: 1fr;
  }
}

.side h4 {
  margin: 0 0 var(--pn-space-2);
  padding-bottom: 4px;
  border-bottom: 1px solid var(--pn-border);
}

.side ul {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.reason {
  display: -webkit-box;
  margin: 0 0 6px;
  overflow: hidden;
  color: var(--pn-text-muted);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  line-clamp: 3;
}

.reason b {
  color: var(--pn-text);
  font-weight: 600;
}

.dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 5px;
  border-radius: 50%;
  vertical-align: 1px;
}

.none {
  margin: 0;
}

.settle {
  margin: 0;
  padding: 10px var(--pn-space-3);
  border-radius: var(--pn-radius);
  background: var(--pn-surface-muted);
  color: var(--pn-text);
  line-height: 1.5;
}

.settle .pn-label {
  display: block;
  margin-bottom: 2px;
  color: var(--pn-text-muted);
}

.foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3);
  font-size: 13px;
}

.go {
  min-height: var(--pn-control-height-sm);
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  cursor: pointer;
}

.go:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}

.go:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}
</style>
