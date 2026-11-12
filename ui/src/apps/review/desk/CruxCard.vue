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
.crux {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3);
  border: 1px solid var(--pn-border);
  background: var(--pn-surface);
  font-size: var(--pn-text-sm);
  min-width: 0;
  container-type: inline-size;
}

.crux.is-agenda {
  border-color: var(--pn-accent);
  box-shadow: inset 0 0 0 1px var(--pn-accent);
}

.crux.is-settled {
  border-color: var(--pn-own-you);
}

.crux.is-left {
  border: 1px dashed var(--pn-signal);
}

.head {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
}

.spread {
  color: var(--pn-text-muted);
}

.spread.wide {
  padding: 0 4px;
  border: 1px solid var(--pn-signal);
}

.state {
  margin-left: auto;
  color: var(--pn-text-muted);
}

.question {
  margin: 0;
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  font-weight: 500;
  line-height: 1.4;
  overflow-wrap: anywhere;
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
  gap: var(--pn-space-3);
}

@container (max-width: 360px) {
  .sides {
    grid-template-columns: 1fr;
  }
}

.side h4 {
  margin: 0 0 var(--pn-space-1);
  padding-bottom: 2px;
  border-bottom: 1px solid var(--pn-border);
}

.side ul {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.reason {
  display: -webkit-box;
  margin: 0 0 2px;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}

.dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 4px;
  border-radius: 50%;
  vertical-align: 1px;
}

.none {
  margin: 0;
}

.settle {
  margin: 0;
  padding-top: var(--pn-space-2);
  border-top: 1px solid var(--pn-border);
  color: var(--pn-text);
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
}

.go {
  min-height: var(--pn-control-height);
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  cursor: pointer;
}

.go:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}
</style>
