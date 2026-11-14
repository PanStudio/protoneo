<script setup lang="ts">
// One claim on the map. Closed, it is the claim, how well the paper holds it up
// and why, and a word on what the panel said. Open, it is the paper's own quote,
// the results behind it with the figures that show them (or, with none, where
// it states its number again), any number no quote holds, what narrows it, and
// the panel's statements; each opens on the page.
import { computed, ref } from 'vue'
import EventRef from '../../../kernel/record/EventRef.vue'
import SeatText from '../../../kernel/record/SeatText.vue'
import type { Roster } from '../../../kernel/run/display'
import { readable } from '../../../kernel/source/printed'
import PButton from '../../../kernel/ui/PButton.vue'
import { numberRuns } from './brief'
import { SUPPORT, spoken, type MapClaim } from './claimsMap'
import SupportGlyph from './SupportGlyph.vue'

const props = defineProps<{ claim: MapClaim; open: boolean; current: boolean; who: Roster | null }>()
const emit = defineEmits<{ toggle: []; span: [spanId: string, quote: string | null] }>()

const SAID = 3
const all = ref(false)
const id = computed(() => `claim-${props.claim.nodeId}`)
const human = (speaker: string) => props.who?.human?.(speaker) ?? false
/** Words as set, cut where they carry a number. */
const runs = (text: string) => numberRuns(readable(text))
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

const panel = computed(() => {
  const said = props.claim.said
  const strengths = said.filter((s) => s.stance === 'strength').length
  const weaknesses = said.filter((s) => s.stance === 'weakness').length
  const rest = said.length - strengths - weaknesses
  return [strengths && plural(strengths, 'strength'), weaknesses && plural(weaknesses, 'weakness', 'weaknesses'), rest && plural(rest, 'note')].filter(Boolean).join(', ')
})
const said = computed(() => (all.value ? props.claim.said : props.claim.said.slice(0, SAID)))
const detail = computed(() => (props.claim.detail && props.claim.detail !== props.claim.label ? props.claim.detail : null))
</script>

<template>
  <article :class="['claim', { open }]">
    <button type="button" class="row" :data-line="claim.nodeId" :aria-expanded="open" :aria-controls="id" :aria-current="current ? 'true' : undefined" @click="emit('toggle')">
      <SupportGlyph class="mark" :support="claim.support" />
      <span class="text">
        <span class="label"><template v-for="(r, i) in runs(claim.label)" :key="i"><b v-if="r.number" class="n">{{ r.text }}</b><template v-else>{{ r.text }}</template></template></span>
        <span class="why"><span class="word">{{ SUPPORT[claim.support] }}.</span> {{ claim.why }}</span>
        <span v-if="panel || claim.cruxes.length" class="said">
          <template v-if="panel">Panel: {{ panel }}</template><span v-if="claim.cruxes.length" class="disputed"><span aria-hidden="true">◆</span> disputed</span>
        </span>
      </span>
      <span v-if="claim.page !== null" class="page">p. {{ claim.page }}</span>
    </button>

    <div v-if="open" :id="id" class="body">
      <p v-if="detail" class="detail">{{ detail }}</p>
      <button v-if="claim.spanId && claim.quote" type="button" class="quote" @click="emit('span', claim.spanId, claim.quote)">
        <span class="words">“{{ readable(claim.quote) }}”</span>
        <span v-if="!claim.held" class="lost">Not found in the paper as quoted.</span>
      </button>
      <p v-if="claim.shown.length" class="points">
        It points to
        <button v-for="s in claim.shown" :key="s.label" type="button" class="chip" @click="emit('span', s.spanId, null)">{{ s.label }}</button>
      </p>

      <section class="part" :aria-labelledby="`${id}-behind`">
        <h4 :id="`${id}-behind`" class="pn-label">Behind it</h4>
        <ul v-if="claim.backing.length" class="list">
          <li v-for="b in claim.backing" :key="b.nodeId">
            <button type="button" class="item" :disabled="!b.spanId" @click="b.spanId && emit('span', b.spanId, b.quote)">
              <span class="text">
                <span><template v-for="(r, i) in runs(b.label)" :key="i"><b v-if="r.number" class="n">{{ r.text }}</b><template v-else>{{ r.text }}</template></template></span>
                <span v-if="b.section || b.via || b.match" class="via">{{ [b.section, b.via && `through “${b.via}”`, b.match && `found by its ${b.match}, not linked`].filter(Boolean).join(' · ') }}</span>
                <span v-if="!b.held" class="lost">Its quote is not in the paper, so it does not count.</span>
              </span>
              <span class="where">
                <span v-for="s in b.shown" :key="s.label" class="chip">{{ s.label }}</span>
                <span v-if="b.page !== null" class="page">p. {{ b.page }}</span>
              </span>
            </button>
          </li>
        </ul>
        <p v-else class="quiet">{{ claim.claims ? 'Only claims, no result. They are on this map too.' : claim.echo ? 'No result was linked to it, but the paper states its number again:' : 'No result was linked to it. The paper may still argue it in prose.' }}</p>
        <button v-for="e in claim.echo ? [claim.echo] : []" :key="e.spanId" type="button" class="item echo" @click="emit('span', e.spanId, e.quote)">
          <span class="text"><span class="src">“<template v-for="(r, i) in runs(e.quote)" :key="i"><b v-if="r.number" class="n">{{ r.text }}</b><template v-else>{{ r.text }}</template></template>”</span><span class="via"><span v-if="e.page !== null" class="page">p. {{ e.page }}</span><span v-for="s in e.shown" :key="s.label" class="chip">{{ s.label }}</span>found by its {{ spoken(e.quantity) }}, not linked</span></span>
        </button>
        <p v-if="claim.missing.length" class="missing">
          <span class="flag" aria-hidden="true" />
          <span>In the claim but in no quote behind it: <b v-for="(m, i) in claim.missing" :key="m" class="n">{{ m }}<template v-if="i < claim.missing.length - 1">, </template></b>.</span>
        </p>
      </section>

      <section v-if="claim.limits.length" class="part" :aria-labelledby="`${id}-limits`">
        <h4 :id="`${id}-limits`" class="pn-label">What narrows it</h4>
        <ul class="list">
          <li v-for="l in claim.limits" :key="l.nodeId">
            <button type="button" class="item" :disabled="!l.spanId" @click="l.spanId && emit('span', l.spanId, l.quote)">
              <span class="text">{{ readable(l.label) }}</span>
              <span v-if="l.page !== null" class="where"><span class="page">p. {{ l.page }}</span></span>
            </button>
          </li>
        </ul>
      </section>

      <section v-if="claim.said.length || claim.cruxes.length" class="part" :aria-labelledby="`${id}-panel`">
        <h4 :id="`${id}-panel`" class="pn-label">What the panel said</h4>
        <ul class="list">
          <li v-for="c in claim.cruxes" :key="c.id" class="stmt crux">
            <p class="meta"><span class="diamond" aria-hidden="true">◆</span><b>Disputed</b></p>
            <p class="say"><SeatText :text="c.text" :speaker="c.speaker ?? null" /></p>
          </li>
          <li v-for="s in said" :key="s.event.eventId" :class="['stmt', human(s.event.speaker) ? 'pn-yours' : 'pn-pencil']">
            <p class="meta">
              <span :class="['pn-sign', human(s.event.speaker) ? 'pn-sign--ink' : 'pn-sign--pencil']" aria-hidden="true" />
              <b class="pn-who" :style="{ '--who': who?.color(s.event.speaker) }">{{ who?.short(s.event.speaker) ?? s.event.speaker }}</b>
              <span class="stance">{{ s.stance ?? s.event.kind }}</span>
              <EventRef :ids="[s.event.eventId]" :label="s.event.eventId" />
              <button v-if="s.page !== null" type="button" class="at" @click="emit('span', s.spanId, s.quote)">p. {{ s.page }}</button>
            </p>
            <p class="say"><SeatText :text="s.event.text" :speaker="s.event.speaker" /></p>
          </li>
        </ul>
        <PButton v-if="claim.said.length > SAID" class="more" size="sm" variant="ghost" :icon="all ? undefined : 'down'" :aria-expanded="all" @click="all = !all">
          {{ all ? 'Fewer' : `${claim.said.length - SAID} more` }}
        </PButton>
      </section>
    </div>
  </article>
</template>

<style scoped>
.claim {
  margin-left: calc(-1 * var(--note-gutter, var(--pn-space-3)));
  border-radius: 0 var(--pn-radius) var(--pn-radius) 0;
}

.claim.open {
  background: var(--pn-pencil-ground);
}

.row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: start;
  gap: var(--pn-space-2);
  width: 100%;
  padding: 7px var(--pn-space-2) 7px var(--note-gutter, var(--pn-space-3));
  border: 0;
  border-radius: inherit;
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.4 var(--pn-font);
  text-align: left;
  cursor: pointer;
  transition: background var(--pn-dur-1) var(--pn-ease);
}

.row:hover {
  background: var(--pn-pencil-ground);
}

/* The claim in hand is yours: an ink rule over the note's pencil one. */
.row[aria-current='true'] {
  box-shadow: inset 3px 0 0 var(--pn-ink);
}

.mark {
  margin-top: 0.3lh;
}

.text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  overflow-wrap: anywhere;
}

.label {
  font-weight: 550;
}

/* Proportional figures: in this face a tabular point is as wide as a digit. */
.n {
  font-weight: 650;
}

.why,
.said,
.via,
.quiet,
.stance {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.4;
}

.word {
  color: var(--pn-text);
  font-weight: 550;
}

.said {
  display: flex;
  flex-wrap: wrap;
  column-gap: var(--pn-space-2);
}

.disputed,
.diamond {
  color: var(--pn-own-panel);
}

.page,
.at {
  padding-top: 2px;
  color: var(--pn-text-faint);
  font: 400 var(--pn-text-xs) / 1.4 var(--pn-font-mono);
  white-space: nowrap;
}

.body {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: 0 var(--pn-space-2) var(--pn-space-3) calc(var(--note-gutter, var(--pn-space-3)) + 10px + var(--pn-space-2));
}

.detail {
  margin: 0;
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

/* The paper's own words are in the paper's face. */
.quote {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--pn-space-1) 0 var(--pn-space-1) var(--pn-space-3);
  border: 0;
  border-left: 2px solid var(--pn-border-strong);
  background: none;
  color: var(--pn-text);
  font: italic 400 var(--pn-text-sm) / 1.45 var(--pn-font-source);
  text-align: left;
  cursor: pointer;
}

.quote:hover { border-left-color: var(--pn-ink); }

.lost {
  color: var(--pn-text-muted);
  font: 400 var(--pn-text-xs) / 1.4 var(--pn-font);
}

.part {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

.part > .pn-label { margin: 0; }

.list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: var(--pn-space-2);
  width: 100%;
  margin-left: calc(-1 * var(--pn-space-2));
  padding: 4px var(--pn-space-2);
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.4 var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.item:hover:not(:disabled) { background: var(--pn-surface); }

.item:disabled { cursor: default; }

/* A passage found, not linked: the paper's words in the paper's face, the whole width. */
.echo { grid-template-columns: minmax(0, 1fr); }
.echo .src { font: italic 400 var(--pn-text-sm) / 1.45 var(--pn-font-source); }
.echo .via { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 6px; }

.where {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  align-items: baseline;
  gap: 4px;
}

.chip {
  padding: 0 5px;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-sm);
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-xs) / 1.5 var(--pn-font-mono);
  white-space: nowrap;
}

.points {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

button.chip {
  background: none;
  cursor: pointer;
}

button.chip:hover {
  border-color: var(--pn-ink);
  color: var(--pn-text);
}

.missing {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  margin: 2px 0 0;
  color: var(--pn-text);
  font-size: var(--pn-text-xs);
  line-height: 1.45;
}

.flag {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--pn-warn);
}

.stmt {
  padding: var(--pn-space-1) 0;
}

.stmt + .stmt {
  border-top: 1px solid var(--pn-border);
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: var(--pn-text-xs);
}

.at {
  margin-left: auto;
  padding: 0 2px;
  border: 0;
  background: none;
  cursor: pointer;
}

.at:hover {
  color: var(--pn-ink);
}

.say {
  display: -webkit-box;
  margin: 2px 0 0;
  overflow: hidden;
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 4;
  line-clamp: 4;
}

.more {
  align-self: flex-start;
  margin-left: calc(-1 * var(--pn-space-2));
  color: var(--pn-text-muted);
}
</style>
