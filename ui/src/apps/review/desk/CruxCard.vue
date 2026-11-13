<script setup lang="ts">
// One crux (spec 08 section 6, spec 09): where the seats disagree, drawn as the
// panel's finding in pencil with the one red shape the brand allows, the split
// itself. The question leads, the two positions face each other across a
// vermilion seam, the scores sit on their scale, then what would settle it and
// what you can do about it: read the passage, ask the panel, open the record.
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import EventRef from '../../../kernel/record/EventRef.vue'
import PCite from '../../../kernel/record/PCite.vue'
import SeatText from '../../../kernel/record/SeatText.vue'
import { useRecord } from '../../../kernel/record/context'
import type { Roster } from '../../../kernel/run/display'
import PButton from '../../../kernel/ui/PButton.vue'
import PScoreStrip from '../../../kernel/ui/PScoreStrip.vue'
import type { CruxView } from './crux'
import type { DeskCrux } from './layers'

const props = defineProps<{ crux: DeskCrux; view: CruxView; index: number; who: Roster | null }>()
const emit = defineEmits<{ span: [spanId: string] }>()

const route = useRoute()
const record = useRecord()

const STATES = { open: 'Open', agenda: 'On your agenda', settled: 'Settled in debate', left: 'Left open' } as const
const head = computed(() => `${props.view.state === 'settled' ? 'Crux' : 'Open crux'} ${props.index}`)
// The question leads; the synthesizer's account of it follows, quieter.
const question = computed(() => {
  const m = /^(.+?[?.])\s+(.+)$/s.exec(props.crux.text)
  return m ? { lead: m[1]!, rest: m[2]! } : { lead: props.crux.text, rest: '' }
})
const columns = computed(() => [
  { key: 'a', title: props.view.sides[0], items: props.view.holds },
  { key: 'b', title: props.view.sides[1], items: props.view.disputes },
])
// Two positions a side keep a deck of cruxes scannable; the rest open on demand.
const FIRST = 2
const all = ref(false)
const hidden = computed(() => Math.max(0, props.view.holds.length - FIRST) + Math.max(0, props.view.disputes.length - FIRST))
const facing = computed(() => props.view.holds.length > 0 || props.view.disputes.length > 0)
const ask = computed(() => ({ query: { ...route.query, tab: 'paper', evidence: 'panel', span: props.crux.spanIds[0] ?? route.query.span }, replace: true }))
const first = computed(() => props.crux.events[0] ?? null)
</script>

<template>
  <article :class="['crux', 'pn-pencil', `is-${view.state}`]" :aria-label="`${head}, ${STATES[view.state]}`">
    <header class="head">
      <i class="diamond" aria-hidden="true" />
      <b>{{ head }}</b>
      <span v-if="view.spread !== null" class="pn-num spread" :class="{ wide: view.spread >= 2 }">{{ view.spread }} {{ view.spread === 1 ? 'point' : 'points' }} apart</span>
      <span class="state">{{ STATES[view.state] }}</span>
    </header>

    <p class="question"><SeatText :text="question.lead" :speaker="crux.speaker" /></p>
    <details v-if="question.rest" class="more">
      <summary><SeatText :text="question.rest.slice(0, 90)" :speaker="crux.speaker" />…</summary>
      <p><SeatText :text="question.rest" :speaker="crux.speaker" /></p>
    </details>

    <div v-if="facing" class="face">
      <section v-for="col in columns" :key="col.key" :class="['side', col.key]">
        <h4 class="pn-label">{{ col.title }} <span class="pn-num">{{ col.items.length }}</span></h4>
        <p v-if="!col.items.length" class="pn-faint none">No seat.</p>
        <ul v-else>
          <li v-for="s in all ? col.items : col.items.slice(0, FIRST)" :key="s.eventId">
            <p class="reason">
              <b class="pn-who" :style="{ '--who': who?.color(s.speaker) }">{{ who?.short(s.speaker) ?? s.speaker }}</b> <SeatText :text="s.text" :speaker="s.speaker" />
            </p>
            <PCite v-if="s.citation" :quote="s.citation.quote" :status="s.citation.status" :citation="s.citation" :numbers="s.numbers" :lines="1" />
          </li>
        </ul>
      </section>
      <span class="seam" aria-hidden="true"><i /></span>
    </div>
    <button v-if="hidden" type="button" class="all" :aria-expanded="all" @click="all = !all">
      {{ all ? 'Show fewer positions' : `Show ${hidden} more ${hidden === 1 ? 'position' : 'positions'}` }}
    </button>

    <PScoreStrip v-if="view.values.length > 1" :min="view.min" :max="view.max" :values="view.values" :median="view.median" label="Where each seat stands" />

    <p v-if="crux.settle" class="settle"><span class="pn-label">What would settle it</span> <SeatText :text="crux.settle" :speaker="crux.speaker" /></p>

    <footer class="foot">
      <PButton v-if="crux.spanIds.length" size="sm" icon="document" @click="emit('span', crux.spanIds[0]!)">
        {{ crux.spanIds.length === 1 ? 'Show the passage' : `Show the first of ${crux.spanIds.length} passages` }}
      </PButton>
      <PButton size="sm" variant="ghost" icon="chat" :to="ask">Ask the panel</PButton>
      <PButton v-if="first && record?.openEvent" size="sm" variant="ghost" icon="history" @click="record.openEvent(first)">In the record</PButton>
      <EventRef v-if="view.movedBy" :ids="[view.movedBy]" label="Who moved" />
      <span v-if="!crux.spanIds.length" class="pn-faint nopass">No passage is cited for it yet.</span>
    </footer>
  </article>
</template>

<style scoped>
.crux {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding-block: var(--pn-space-3) var(--pn-space-3);
  padding-right: var(--pn-space-4);
  font-size: var(--pn-text-sm);
  min-width: 0;
  container-type: inline-size;
}

/* On your agenda: you put it there, so it carries your rule. */
.crux.is-agenda {
  box-shadow: inset 0 0 0 1px var(--pn-ink-line);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.head b {
  font-weight: 650;
}

/* The disagreement's one shape: a vermilion diamond, hollow once debate settled it. */
.diamond {
  flex: none;
  width: 9px;
  height: 9px;
  background: var(--pn-signal);
  transform: rotate(45deg);
}

.is-settled .diamond {
  background: none;
  box-shadow: inset 0 0 0 1.5px var(--pn-graphite);
}

.spread {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.spread.wide {
  color: var(--pn-text);
  font-weight: 650;
}

.state {
  margin-left: auto;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  font-weight: 550;
}

.question {
  margin: 0;
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  font-weight: 600;
  line-height: 1.38;
  overflow-wrap: anywhere;
  text-wrap: pretty;
}

.more {
  color: var(--pn-text-muted);
  line-height: 1.5;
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

/* The two positions face each other; the seam between them is the split. */
.face {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--pn-space-3) calc(var(--pn-space-5) * 2);
}

.seam {
  position: absolute;
  inset: 0 auto 0 50%;
  width: 2px;
  margin-left: -1px;
  background: var(--pn-signal);
}

.seam i {
  position: absolute;
  top: 2px;
  left: -4px;
  width: 10px;
  height: 10px;
  background: var(--pn-signal);
  transform: rotate(45deg);
}

.is-settled .seam,
.is-settled .seam i {
  background: var(--pn-pencil-line);
}

.is-left .seam {
  background: repeating-linear-gradient(180deg, var(--pn-signal) 0 5px, transparent 5px 9px);
}

.side.b {
  grid-column: 2;
  grid-row: 1;
}

@container (max-width: 460px) {
  .face {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-4);
  }

  .side.b {
    grid-column: 1;
    grid-row: 2;
    padding-top: var(--pn-space-3);
    border-top: 2px solid var(--pn-signal);
  }

  .is-settled .side.b {
    border-top-color: var(--pn-pencil-line);
  }

  .is-left .side.b {
    border-top-style: dashed;
  }

  .seam {
    display: none;
  }
}

.side h4 {
  margin: 0 0 var(--pn-space-2);
  color: var(--pn-text-muted);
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
  line-height: 1.5;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 4;
  line-clamp: 4;
}

.reason b {
  font-weight: 600;
}

.none {
  margin: 0;
}

.all {
  align-self: flex-start;
  min-height: var(--pn-control-height-sm);
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: inherit;
  font-weight: 550;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

.all:hover {
  color: var(--pn-text);
}

.all:focus-visible {
  outline: var(--pn-focus-ring);
  outline-offset: 2px;
}

.settle {
  margin: 0;
  padding-top: var(--pn-space-2);
  border-top: 1px solid var(--pn-pencil-line);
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
  gap: var(--pn-space-2);
}

.nopass {
  font-size: var(--pn-text-xs);
}
</style>
