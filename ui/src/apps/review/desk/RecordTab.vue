<script setup lang="ts">
// The Record tab (spec 08, section 7): the run's lifecycle as one band per
// stage with an owner rule, its weightiest events and what it cost; choosing
// an event shows the whole record as it stood then, until "Back to now".
import { computed, ref, watch } from 'vue'
import RecordExplorer from '../../../kernel/record/RecordExplorer.vue'
import type { CitationSelection, LedgerEntry } from '../../../kernel/run/adapters'
import { roster } from '../../../kernel/run/display'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import { formatDuration, formatTokens } from '../../../kernel/ui/status'
import { recordBands, type Band } from './record'

const props = defineProps<{ run: RunStore; focus?: string | null }>()
const emit = defineEmits<{ citation: [selection: CitationSelection] }>()

const who = computed(() => roster(props.run.participants))
const bands = computed(() => recordBands(props.run.steps, props.run.ledger))
const asOf = ref<{ seq: number; eventId: string; band: string } | null>(null)
const picked = ref<string | null>(props.focus ?? null)
const open = ref(new Set<string>())
watch(() => props.focus, (f) => f && (picked.value = f))

function choose(e: LedgerEntry, band: Band): void {
  asOf.value = { seq: e.seq, eventId: e.eventId, band: band.label }
  picked.value = e.eventId
}

function backToNow(): void {
  asOf.value = null
}

function toggle(id: string): void {
  const next = new Set(open.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  open.value = next
}

const shown = (b: Band) => (open.value.has(b.id) ? b.events : b.top)
const model = (name: string) => name.split('/').at(-1) ?? name
const later = (e: LedgerEntry) => asOf.value !== null && e.seq > asOf.value.seq
</script>

<template>
  <div class="record">
    <ol class="life" aria-label="The run by stage">
      <li v-for="b in bands" :key="b.id" :class="['band', `own-${b.owner}`]">
        <header>
          <b>{{ b.label }}</b>
          <span v-if="b.events.length" class="pn-num pn-faint">{{ b.events.length }} {{ b.events.length === 1 ? 'event' : 'events' }}</span>
          <span v-if="b.owner === 'human'" class="pn-label you">Yours</span>
        </header>
        <p v-if="!b.events.length && b.owner === 'human'" class="none">You chose what the panel would debate. The choice is in the Agenda tab.</p>
        <ul v-else class="events">
          <li v-for="e in shown(b)" :key="e.eventId">
            <button type="button" :class="['ev', { on: asOf?.eventId === e.eventId, later: later(e) }]" :aria-pressed="asOf?.eventId === e.eventId" @click="choose(e, b)">
              <span class="pn-mono id">{{ e.eventId }}</span>
              <span class="meta"><b class="pn-who" :style="{ '--who': who.color(e.speaker) }">{{ who.short(e.speaker) }}</b> {{ e.kind }}</span>
              <span class="text">{{ e.text || e.kind }}</span>
            </button>
          </li>
        </ul>
        <button v-if="b.events.length > b.top.length" type="button" class="all" @click="toggle(b.id)">
          {{ open.has(b.id) ? 'Only the main events' : `All ${b.events.length} events` }}
        </button>
        <footer class="pn-mono foot">
          <span v-for="m in b.models" :key="m.name" :title="m.name">{{ model(m.name) }} ×{{ m.turns }}</span>
          <span v-if="b.tokens">{{ formatTokens(b.tokens) }} tok</span>
          <span v-if="b.seconds">{{ formatDuration(b.seconds) }}</span>
          <span v-if="!b.models.length && b.owner === 'human'">no model · your decision</span>
        </footer>
      </li>
    </ol>

    <div class="explore">
      <div v-if="asOf" class="asof" role="status">
        <span><b>As of {{ asOf.eventId }}</b> · {{ asOf.band }}</span>
        <span class="pn-faint">Later events are hidden.</span>
        <PButton size="sm" variant="primary" @click="backToNow">Back to now</PButton>
      </div>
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

.life {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

/* The owner rule in the gutter: hatched for the machine, solid ink for you. */
.band {
  position: relative;
  overflow: hidden;
  padding: var(--pn-space-3) var(--pn-space-3) 0 calc(var(--pn-rule-own) + var(--pn-space-3));
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.band::before {
  content: '';
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 4px;
  background: var(--pn-hatch);
}

.band.own-human::before {
  background: var(--pn-own-you);
}

header {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  margin-bottom: var(--pn-space-2);
  padding-inline: var(--pn-space-1);
}

header b {
  font-size: var(--pn-text-md);
  font-weight: 600;
  letter-spacing: -0.01em;
}

header .pn-num {
  font-size: var(--pn-text-xs);
}

.you {
  margin-left: auto;
  color: var(--pn-text);
}

.events {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0;
  list-style: none;
}

.ev {
  display: grid;
  grid-template-columns: 2.6em minmax(0, 1fr);
  gap: 2px var(--pn-space-2);
  align-items: baseline;
  width: 100%;
  padding: 6px var(--pn-space-1);
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text);
  font: inherit;
  font-size: var(--pn-text-sm);
  text-align: left;
  cursor: pointer;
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

.id {
  color: var(--pn-text-faint);
  font-size: 12px;
}

.meta {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.meta b {
  margin-right: 4px;
  font-size: var(--pn-text-xs);
}

.text {
  display: -webkit-box;
  grid-column: 2;
  color: var(--pn-text-muted);
  line-height: 1.4;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}

.none {
  margin: 0;
  padding-inline: var(--pn-space-1);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.all {
  margin: var(--pn-space-1) 0 0;
  padding: 0 var(--pn-space-1);
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  font-size: var(--pn-text-sm);
  cursor: pointer;
}

/* The stage's cost, on a strip along the card's foot. */
.foot {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--pn-space-3);
  margin: var(--pn-space-3) calc(-1 * var(--pn-space-3)) 0 calc(-1 * var(--pn-space-3));
  padding: var(--pn-space-2) var(--pn-space-3) var(--pn-space-2) calc(var(--pn-space-3) + var(--pn-space-1));
  border-top: 1px solid var(--pn-border);
  background: var(--pn-bg);
  color: var(--pn-text-faint);
  font-size: 12px;
}

.foot:empty {
  padding-block: var(--pn-space-1);
  border: 0;
  background: none;
}

.asof {
  position: sticky;
  top: 0;
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-4);
  margin-bottom: var(--pn-space-3);
  padding: var(--pn-space-2) var(--pn-space-2) var(--pn-space-2) var(--pn-space-4);
  border-radius: var(--pn-radius-md);
  background: var(--pn-accent-soft);
  box-shadow: inset 3px 0 0 var(--pn-accent);
  font-size: var(--pn-text-sm);
}

.asof .pn-faint {
  margin-right: auto;
}
</style>
