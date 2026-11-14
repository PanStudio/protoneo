<script setup lang="ts">
// The Panel tab once the panel has spoken (spec 09). Everything here is the
// machines' work, so it is drawn in pencil and signed: what the panel concluded
// and where its seats still disagree lead the main column, the scores follow as
// one comparison grid, and every seat's own assessment stands beside them as an
// exchange with its model, where it ran, what it spent and how its quotes held.
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PCite from '../../../kernel/record/PCite.vue'
import RecordProse from '../../../kernel/record/RecordProse.vue'
import SynthesisView from '../../../kernel/record/SynthesisView.vue'
import { useRecord } from '../../../kernel/record/context'
import { readSynthesis } from '../../../kernel/record/synthesis'
import { roster } from '../../../kernel/run/display'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PExchange from '../../../kernel/ui/PExchange.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { formatTokens } from '../../../kernel/ui/status'
import { boardSeats, criterionStrips, seatRows } from './board'
import CruxDeck from './CruxDeck.vue'
import { openCruxes, settledCruxes } from './layers'
import type { FactInputs } from './passage'
import ScoreGrid, { type GridRow } from './ScoreGrid.vue'
import { participant, quoteStatuses, seatSummary, sourceOf, spent, synthesisNote, whereOf } from './seats'

const props = defineProps<{ run: RunStore }>()

const route = useRoute()
const router = useRouter()
const record = useRecord()

const who = computed(() => roster(props.run.participants))
const turns = computed(() => Object.values(props.run.feed.turns))
const seats = computed(() => seatRows(boardSeats(props.run.participants), turns.value, props.run.ledger))
const strips = computed(() => criterionStrips(props.run.criteria, props.run.snapshot, who.value))
const note = computed(() => synthesisNote(props.run.ledger))
const synthesis = computed(() => readSynthesis(note.value?.ext))

const writer = computed(() => participant(props.run.participants, note.value?.speaker))
const writerSpent = computed(() => (note.value ? spent(turns.value, note.value.speaker) : null))

function cost(n: { turns: number; tokens: number } | null): string | null {
  if (!n || !n.turns) return null
  return `${n.turns} ${n.turns === 1 ? 'turn' : 'turns'} · ${formatTokens(n.tokens)} tokens`
}

function cell(seat: string, criterionId: string): number | null {
  const v = props.run.snapshot?.stances[seat]?.[criterionId]?.value
  return typeof v === 'number' ? v : null
}

const gridSeats = computed(() => seats.value.map((s) => ({ id: s.id, label: who.value.short(s.id), color: who.value.color(s.id) })))
const gridRows = computed<GridRow[]>(() =>
  strips.value.map((c) => ({
    criterionId: c.criterionId,
    title: c.title,
    min: c.min,
    max: c.max,
    median: c.median,
    spread: c.spread,
    cells: Object.fromEntries(seats.value.map((s) => [s.id, cell(s.id, c.criterionId)])),
  })),
)

const cards = computed(() =>
  seats.value.map((s) => ({
    ...s,
    summary: seatSummary(props.run.ledger, s.id),
    statuses: quoteStatuses(props.run.ledger, s.id),
    where: whereOf(participant(props.run.participants, s.id)?.model),
  })),
)

// The cruxes find their passages on the source most quotes point at.
const sourceId = computed(() => sourceOf(props.run.ledger) ?? '')
const titles = computed(() => new Map(props.run.criteria.map((c) => [c.criterionId, c.title])))
const inputs = computed<FactInputs>(() => ({
  sourceId: sourceId.value,
  ledger: props.run.ledger,
  cruxes: openCruxes(props.run.ledger, props.run.snapshot, sourceId.value, (id) => titles.value.get(id) ?? id),
  snapshot: props.run.snapshot,
  criteria: props.run.criteria,
  analysis: null,
  compliance: null,
}))
const settled = computed(() => settledCruxes(props.run.ledger, sourceId.value))
const disputed = computed(() => inputs.value.cruxes.length)

function showSpan(span: string): void {
  void router.replace({ query: { ...route.query, tab: 'paper', span } })
}
</script>

<template>
  <!-- Until the record is read, nothing here may say the panel wrote nothing:
       the board keeps its frame and a pencil sketch of what is coming. -->
  <div v-if="!run.ledgerKnown" class="board wait" aria-busy="true">
    <div class="main">
      <section class="concluded">
        <h2 class="pn-eyebrow">What the panel concluded</h2>
        <PSkeleton :lines="9" />
      </section>
    </div>
    <section class="seats">
      <h2 class="pn-eyebrow">The seats</h2>
      <PSkeleton v-for="s in seats" :key="s.id" :lines="4" class="seat-wait" />
    </section>
  </div>
  <div v-else class="board">
    <div class="main">
      <section class="concluded" aria-labelledby="concl-h">
        <h2 id="concl-h" class="pn-eyebrow">What the panel concluded</h2>
        <PExchange
          v-if="note"
          kind="Conclusion"
          :who="writer ? `${writer.role} for the panel` : 'The panel'"
          :model="writer?.model ?? null"
          :where="whereOf(writer?.model)"
          :cost="cost(writerSpent)"
          :statuses="note.citations.length ? note.citations.map((c) => c.status) : null"
          :lines="7"
        >
          <RecordProse :text="note.text" :speaker="note.speaker" />
          <template #quotes>
            <PCite v-for="(c, i) in note.citations.slice(0, 3)" :key="i" :quote="c.quote" :status="c.status" :citation="c" :lines="2" />
          </template>
          <template v-if="record?.openEvent" #actions>
            <PButton size="sm" variant="ghost" icon="history" title="In the record" @click="record.openEvent(note.eventId)"><span class="say">In the record</span></PButton>
          </template>
        </PExchange>
        <p v-else class="pn-faint">The panel wrote no synthesis, so there is no conclusion to read. Each seat's assessment is beside this.</p>
        <SynthesisView v-if="synthesis" class="agreed" :synthesis="synthesis" :speaker="note?.speaker" :only="['agree', 'plan']" />
      </section>

      <section class="scores" aria-labelledby="scores-h">
        <h2 id="scores-h" class="pn-eyebrow">Scores by criterion</h2>
        <p v-if="!gridRows.length" class="pn-faint">No seat has scored yet.</p>
        <ScoreGrid v-else :seats="gridSeats" :rows="gridRows" />
      </section>
      <section class="cruxes" aria-labelledby="crux-h">
        <h2 id="crux-h" class="pn-eyebrow">Where the seats disagree <span v-if="disputed" class="pn-num">{{ disputed }}</span></h2>
        <CruxDeck :inputs="inputs" :settled="settled" :who="who" :closed="run.isTerminal" @span="showSpan" />
      </section>

    </div>

    <section class="seats" aria-labelledby="seats-h">
      <h2 id="seats-h" class="pn-eyebrow">The seats <span class="pn-num">{{ cards.length }}</span></h2>
      <p v-if="strips.length" class="key">Scores beside each name, in order: {{ strips.map((c) => c.title).join(', ') }}.</p>
      <PExchange
        v-for="s in cards"
        :key="s.id"
        kind="Assessment"
        :who="s.role"
        :model="s.model ?? 'model not recorded'"
        :where="s.where"
        :cost="cost(s)"
        :statuses="s.statuses.length ? s.statuses : null"
        :lines="4"
        dense
      >
        <RecordProse v-if="s.summary" :text="s.summary.text" :speaker="s.id" />
        <p v-else class="pn-faint">This seat left no summary of its own.</p>
        <template v-if="strips.length" #aside>
          <span class="cells" :aria-label="`${s.role}: scores`">
            <PScoreCell v-for="c in strips" :key="c.criterionId" size="sm" :value="cell(s.id, c.criterionId)" :min="c.min" :max="c.max" :title="`${s.role} on ${c.title}`" />
          </span>
        </template>
        <template v-if="s.cites.length" #quotes>
          <PCite v-for="q in s.cites" :key="q.eventId + q.citation.spanId" :quote="q.citation.quote" :status="q.citation.status" :citation="q.citation" :numbers="q.numbers" :lines="2" />
        </template>
        <template v-if="s.summary && record?.openEvent" #actions>
          <PButton size="sm" variant="ghost" icon="history" title="In the record" @click="record.openEvent(s.summary.eventId)"><span class="say">In the record</span></PButton>
        </template>
      </PExchange>
    </section>
  </div>
</template>

<style scoped>
/* The panel's word and its disputes in the main column; the seats that wrote
   them stand beside it. One column once the page is too narrow for both. */
.board {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(320px, 420px);
  align-items: start;
  gap: var(--pn-space-7);
  max-width: 1500px;
  margin-inline: auto;
}

@media (max-width: 1100px) {
  .board {
    grid-template-columns: minmax(0, 1fr);
  }
}

/* Tall enough that what follows the board waits below the fold, not in view. */
.board.wait {
  min-height: 46rem;
}

.seat-wait {
  padding: var(--pn-space-4);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
}

.main {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-7);
  min-width: 0;
}

section {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  min-width: 0;
}

h2 {
  display: flex;
  align-items: baseline;
  gap: 6px;
  margin: 0;
}

.agreed {
  margin-top: var(--pn-space-3);
}

/* The seats read as a column of signed slips. */
.seats {
  gap: var(--pn-space-2);
}

.key {
  margin: 0 0 var(--pn-space-1);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  line-height: 1.45;
}

.cells {
  display: inline-flex;
  gap: 2px;
}

.seats :deep(.pn-x .pn-prose) {
  font-size: var(--pn-text-sm);
  line-height: 1.55;
}

/* A seat is narrow: its name on the first line beside its scores, what ran it
   below, and no separator left to open a wrapped line. */
.seats :deep(.pn-x .top) {
  align-items: flex-start;
}

.seats :deep(.pn-prov::after) {
  content: '';
  order: 1;
  flex-basis: 100%;
}

.seats :deep(.pn-prov > :not(.who, .pn-sign)) {
  order: 2;
}

/* From zero, so a long name wraps beside its sign rather than under it. */
.seats :deep(.pn-prov .who) {
  flex: 1 1 0;
}

.seats :deep(.pn-prov .who + .model::before),
.seats :deep(.pn-prov .where + .cost::before) {
  content: none;
}

/* A narrow card keeps the quote check and the way to the record on one line:
   the record's button says its name to a screen reader and on hover only. */
.board :deep(.pn-x .foot) {
  container: exchange-foot / inline-size;
}

@container exchange-foot (max-width: 25rem) {
  .say {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
}
</style>
