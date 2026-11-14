<script setup lang="ts">
// The Record tab (spec 08, section 7; spec 09): the provenance trail. One spine
// runs through the run's stages; a machine's stretch of it is pencil, dotted and
// signed with the models, where they ran and what they cost, and yours is ink.
// Each stage shows its weightiest events as ticks on the spine; choosing one
// shows the whole record as it stood then, until "Back to now". A replay walks
// the record event by event in ledger order, from there or from the start.
import { computed, nextTick, reactive, ref, watch } from 'vue'
import RecordExplorer from '../../../kernel/record/RecordExplorer.vue'
import SeatText from '../../../kernel/record/SeatText.vue'
import type { CitationSelection, LedgerEntry } from '../../../kernel/run/adapters'
import { modelWhere, roster } from '../../../kernel/run/display'
import type { RunStore } from '../../../kernel/stores/run'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { recordBands, type Band } from './record'
import RecordReplay from './RecordReplay.vue'
import { useReplay } from './replay'
import { PLACES, signature } from './trail'

const props = defineProps<{ run: RunStore; focus?: string | null }>()
const emit = defineEmits<{ citation: [selection: CitationSelection] }>()

const who = computed(() => roster(props.run.participants))
const bands = computed(() => recordBands(props.run.steps, props.run.ledger))
const turns = computed(() => new Map(props.run.steps.flatMap((s) => s.turns.map((t) => [t.turnId, t] as const))))
const replay = reactive(useReplay(() => props.run.ledger))
const bandOf = computed(() => new Map(bands.value.flatMap((b) => b.events.map((e) => [e.eventId, b] as const))))
const asOf = computed(() => {
  const e = replay.current
  return e ? { seq: e.seq, eventId: e.eventId, band: bandOf.value.get(e.eventId) ?? null } : null
})
const speaker = computed(() => (replay.current ? { name: who.value.short(replay.current.speaker), color: who.value.color(replay.current.speaker) } : null))
const picked = ref<string | null>(props.focus ?? null)
const open = ref(new Set<string>())
const trail = ref<HTMLElement | null>(null)
watch(() => props.focus, (f) => f && (picked.value = f))

function choose(e: LedgerEntry): void {
  replay.standAt(e.eventId)
}

// The event the record stands at is read in the explorer, and its stage opens on the trail
// so its tick shows; a playing replay keeps that tick in view where the trail is a column.
watch(asOf, async (at) => {
  if (!at) return
  picked.value = at.eventId
  if (at.band && !at.band.top.some((e) => e.eventId === at.eventId)) open.value = new Set([...open.value, at.band.id])
  if (!replay.playing || window.matchMedia('(max-width: 1100px)').matches) return
  await nextTick()
  trail.value?.querySelector('.ev.on')?.scrollIntoView({ block: 'nearest' })
})

function toggle(id: string): void {
  const next = new Set(open.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  open.value = next
}

const shown = (b: Band) => (open.value.has(b.id) ? b.events : b.top)
const model = (name: string) => name.split('/').at(-1) ?? name
const later = (e: LedgerEntry) => asOf.value !== null && e.seq > asOf.value.seq
const mine = (e: LedgerEntry) => who.value.human?.(e.speaker) ?? false
const served = (e: LedgerEntry) => (e.turnId ? (turns.value.get(e.turnId)?.modelServed ?? null) : null)
</script>

<template>
  <div class="record">
    <section ref="trail" class="trail" aria-labelledby="trail-h">
      <header class="trail-head">
        <h2 id="trail-h">How this record was made</h2>
        <p class="key">
          <span><span class="pn-sign pn-sign--pencil" aria-hidden="true" />A machine</span>
          <span><span class="pn-sign pn-sign--ink" aria-hidden="true" />You</span>
        </p>
      </header>
      <!-- The bands fill from the ledger, which lands after the steps: wait for both, then show them once. -->
      <PSkeleton v-if="!run.landed" :lines="12" class="life-wait" />
      <ol v-else class="life" aria-label="The run by stage">
        <li v-for="b in bands" :key="b.id" :class="['stage', `own-${b.owner}`]">
          <header class="node">
            <span :class="['pn-sign', b.owner === 'human' ? 'pn-sign--ink' : 'pn-sign--pencil']" aria-hidden="true" />
            <h3>{{ b.label }}</h3>
            <span v-if="b.events.length" class="pn-num count">{{ b.events.length }} {{ b.events.length === 1 ? 'event' : 'events' }}</span>
            <span v-if="b.owner === 'human'" class="you">Yours</span>
          </header>
          <p v-if="b.owner === 'human'" class="sig ink">No model. Your decision<template v-if="!b.events.length">; the choice is in the Agenda tab</template>.</p>
          <p v-else-if="b.models.length" class="sig">
            <span v-if="signature(b).model" class="pn-mono" :title="signature(b).model!">{{ model(signature(b).model!) }}</span>
            <span v-if="signature(b).where" class="where" :title="PLACES[signature(b).where!].title"><PIcon :name="PLACES[signature(b).where!].icon" :size="12" />{{ PLACES[signature(b).where!].word }}</span>
            <span class="facts"><span v-for="c in signature(b).cost" :key="c">{{ c }}</span></span>
            <span v-if="b.models.length > 1" class="models pn-mono">
              <span v-for="m in b.models" :key="m.name" :title="m.name">{{ model(m.name) }} ×{{ m.turns }}</span>
            </span>
          </p>
          <ol v-if="b.events.length" class="events">
            <li v-for="e in shown(b)" :key="e.eventId" :class="['row', mine(e) ? 'by-you' : 'by-machine']">
              <button type="button" :class="['ev', { on: asOf?.eventId === e.eventId, later: later(e) }]" :aria-pressed="asOf?.eventId === e.eventId" @click="choose(e)">
                <span class="tick" aria-hidden="true" />
                <span class="meta">
                  <b class="pn-who" :style="{ '--who': who.color(e.speaker) }">{{ who.short(e.speaker) }}</b>
                  <span>{{ e.kind }}</span>
                  <span class="pn-mono id">{{ e.eventId }}</span>
                </span>
                <span class="text"><SeatText :text="e.text || e.kind" :speaker="e.speaker" /></span>
                <span v-if="!mine(e) && served(e)" class="by pn-mono" :title="PLACES[modelWhere(served(e))!].title">
                  {{ model(served(e)!) }}<PIcon :name="PLACES[modelWhere(served(e))!].icon" :size="11" />
                </span>
              </button>
            </li>
          </ol>
          <button v-if="b.events.length > b.top.length" type="button" class="all" @click="toggle(b.id)">
            {{ open.has(b.id) ? 'Only the main events' : `All ${b.events.length} events` }}
          </button>
        </li>
      </ol>
    </section>

    <!-- It waits for the record too: until then it would say the ledger is empty, and, stacked under the trail, be pushed down as the trail lands. -->
    <div v-if="run.landed" class="explore">
      <RecordReplay :replay="replay" :band="asOf?.band?.label ?? null" :who="speaker" />
      <RecordExplorer :run="run" :focus="picked" :as-of="asOf?.seq ?? null" @citation="emit('citation', $event)" />
    </div>
  </div>
</template>

<style scoped>
.record {
  display: grid;
  grid-template-columns: minmax(20rem, 26rem) minmax(0, 1fr);
  align-items: start;
  gap: var(--pn-space-6);
}

@media (max-width: 1100px) {
  .record {
    grid-template-columns: minmax(0, 1fr);
  }
}

.trail-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-2) var(--pn-space-4);
  margin-bottom: var(--pn-space-4);
}

h2 {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-lg);
  font-weight: 500;
  letter-spacing: -0.01em;
}

.key {
  display: flex;
  gap: var(--pn-space-3);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.key > span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.life,
.events {
  margin: 0;
  padding: 0;
  list-style: none;
}

/* The spine: a dotted pencil line through a machine's stage, solid ink through yours. */
.stage {
  --spine: 7px;
  position: relative;
  padding: 0 0 var(--pn-space-5) calc(var(--spine) * 2 + var(--pn-space-3));
}

.stage::before {
  content: '';
  position: absolute;
  top: 6px;
  bottom: -6px;
  left: calc(var(--spine) - 1px);
  width: 2px;
  background: repeating-linear-gradient(to bottom, var(--pn-graphite) 0 3px, transparent 3px 7px);
}

.stage:last-child::before {
  bottom: var(--pn-space-5);
}

.stage.own-human::before {
  background: var(--pn-ink);
}

.node {
  position: relative;
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px var(--pn-space-2);
}

/* The stage's sign sits on the spine. */
.node .pn-sign {
  position: absolute;
  left: calc(-1 * (var(--spine) + var(--pn-space-3)) - var(--pn-sign) / 2);
  top: 0.3em;
  box-shadow:
    0 0 0 3px var(--pn-bg),
    inset 0 0 0 1px var(--pn-graphite);
}

.own-human .node .pn-sign {
  box-shadow: 0 0 0 3px var(--pn-bg);
}

h3 {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-lg);
  font-weight: 500;
  line-height: 1.2;
}

.count {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.you {
  margin-left: auto;
  font-size: var(--pn-text-xs);
  font-weight: 650;
  color: var(--pn-ink);
}

.sig {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px var(--pn-space-2);
  margin: 4px 0 var(--pn-space-2);
  font-size: var(--pn-text-xs);
  color: var(--pn-pencil-text);
}

.facts {
  display: contents;
}

.facts > span {
  white-space: nowrap;
}

.facts > span:not(:last-child)::after {
  content: '·';
  margin-left: var(--pn-space-2);
}

.where {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.sig.ink {
  font-size: var(--pn-text-sm);
  color: var(--pn-ink);
}

.models {
  display: flex;
  flex-wrap: wrap;
  gap: 0 var(--pn-space-3);
  flex-basis: 100%;
  font-size: 11px;
  color: var(--pn-text-faint);
}

.ev {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;
  width: 100%;
  padding: 6px var(--pn-space-2);
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text);
  font: inherit;
  font-size: var(--pn-text-sm);
  text-align: left;
  cursor: pointer;
}

/* Each event is a tick on the spine: hollow pencil for a machine, filled ink for you. */
.tick {
  position: absolute;
  left: calc(-1 * (var(--spine) + var(--pn-space-3)) - 3px);
  top: 12px;
  width: 6px;
  height: 6px;
  border-radius: 1px;
  background: var(--pn-bg);
  box-shadow: inset 0 0 0 1.5px var(--pn-graphite);
}

.by-you .tick {
  background: var(--pn-ink);
  box-shadow: none;
}

.ev:hover {
  background: var(--pn-surface-muted);
}

.ev.on {
  background: var(--pn-accent-soft);
  box-shadow: inset 2px 0 0 var(--pn-accent);
}

.ev.later {
  opacity: 0.45;
}

.ev:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: -2px;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 6px;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.meta b {
  font-size: var(--pn-text-xs);
}

.id {
  margin-left: auto;
  font-size: 11px;
}

.text {
  display: -webkit-box;
  color: var(--pn-text-muted);
  line-height: 1.4;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}

/* Your words are ink: full contrast, never folded away. */
.by-you .text {
  color: var(--pn-text);
  font-weight: 500;
  -webkit-line-clamp: 4;
  line-clamp: 4;
}

.by-you .meta b {
  color: var(--pn-ink);
}

.by {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--pn-text-faint);
}

.all {
  margin: var(--pn-space-1) 0 0;
  padding: 0 var(--pn-space-2);
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  font-size: var(--pn-text-sm);
  cursor: pointer;
}
</style>
