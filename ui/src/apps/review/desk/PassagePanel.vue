<script setup lang="ts">
// Everything about the passage in hand: the words, who cited them and whether the
// quote held, what the panel disputes here, the analysis anchored here and any
// compliance finding. Sections with nothing to say are absent.
import { computed } from 'vue'
import PassageHints from '../../../kernel/reading/PassageHints.vue'
import EventRef from '../../../kernel/record/EventRef.vue'
import PCite from '../../../kernel/record/PCite.vue'
import SeatText from '../../../kernel/record/SeatText.vue'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { Roster } from '../../../kernel/run/display'
import type { ObjectEntry, ReferenceEntry, Span } from '../../../kernel/source/adapters'
import type { PassageSelection } from '../../../kernel/source/layers'
import SourceInspector from '../../../kernel/source/SourceInspector.vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import { checkLabel } from '../intake/submissions'
import type { AnalysisNode, PaperAnalysis } from './layers'
import { neighbors, type PassageFacts } from './passage'

export type ComposeKind = 'question' | 'challenge' | 'note'

const props = defineProps<{
  passage: PassageSelection | null
  object: ObjectEntry | null
  reference: ReferenceEntry | null
  node: AnalysisNode | null
  facts: PassageFacts
  analysis: PaperAnalysis | null
  spans: readonly Span[]
  figureUrl: (spanId: string) => string
  who: Roster | null
  /** The chair can act on this passage. */
  actions: boolean
  /** The run has finished, so only a question still works (D-33). */
  closed: boolean
  /** The composer is open under this passage and quotes it itself. */
  composing: boolean
  /** The paper's title, which the parser files top-level passages under; it is not a section. */
  title?: string | null
  /** The model behind each seat, for signing what a machine wrote. */
  models?: ReadonlyMap<string, string | null>
}>()
const emit = defineEmits<{
  compose: [kind: ComposeKind, target: LedgerEntry | null]
  node: [node: AnalysisNode]
  span: [spanId: string]
}>()

const byId = computed(() => new Map(props.spans.map((s) => [s.spanId, s])))
const first = computed(() => (props.passage?.spanIds[0] ? (byId.value.get(props.passage.spanIds[0]) ?? null) : null))
const quote = computed(() => (props.passage?.quote ?? first.value?.text ?? '').replace(/^#+\s+/, ''))
const page = computed(() => props.passage?.page ?? first.value?.locator.page ?? null)
const plain = (text: string) => text.replace(/\s+/g, ' ').trim().toLowerCase()
/** The section path, less the paper title and, for a heading, the heading the quote already shows. */
const section = computed(() => {
  const skip = new Set([plain(props.title ?? ''), plain(quote.value)])
  return (first.value?.locator.sectionPath ?? []).filter((part) => !skip.has(plain(part))).join(' / ')
})
const detail = computed(() => !!props.object || !!props.reference)
const empty = computed(() => !props.passage && !detail.value && !props.node)
const links = computed(() => props.facts.nodes.map((n) => ({ node: n, neighbors: neighbors(n, props.analysis) })))
const soleTarget = computed(() => (props.facts.citing.length === 1 ? props.facts.citing[0]!.event : null))
const human = (id: string) => props.who?.human?.(id) ?? false
const modelOf = (id: string) => props.models?.get(id) ?? null
const shortModel = (id: string) => modelOf(id)?.split('/').pop() ?? null
</script>

<template>
  <div class="passage-panel">
    <PassageHints v-if="empty" />

    <SourceInspector
      v-if="detail"
      class="detail"
      :selection="null"
      :object="object"
      :reference="reference"
      :spans="spans"
      :figure-url="figureUrl"
      @span-link="emit('span', $event)"
    />
    <section v-else-if="quote && !composing" class="head pn-paper">
      <p class="where">
        <span class="pn-sign pn-sign--paper" aria-hidden="true" />
        <span class="by">Paper</span>
        <span v-if="page !== null" class="loc">p. {{ page }}</span>
        <span v-if="section" class="sec">{{ section }}</span>
      </p>
      <blockquote class="quote">{{ quote }}</blockquote>
    </section>
    <p v-else-if="passage && !composing" class="where">This text sits outside every parsed span.</p>

    <div v-if="actions && passage && !composing" class="actions">
      <p class="you"><span class="pn-sign pn-sign--ink" aria-hidden="true" />You, as chair, on this passage</p>
      <PButton size="sm" icon="chat" @click="emit('compose', 'question', null)">Ask</PButton>
      <PButton size="sm" :disabled="closed" @click="emit('compose', 'challenge', soleTarget)">Challenge</PButton>
      <PButton size="sm" :disabled="closed" @click="emit('compose', 'note', null)">Note</PButton>
      <p v-if="closed" class="hint">The run has finished, so you can only ask.</p>
    </div>
    <slot name="composer" />

    <section v-if="facts.citing.length" class="block" aria-label="Who cited it">
      <h3 class="pn-label">Who cited it <span class="n">{{ facts.citing.length }}</span></h3>
      <ul class="list">
        <li
          v-for="c in facts.citing"
          :key="`${c.event.eventId}:${c.citation.quote}`"
          :class="['item', human(c.event.speaker) ? 'ink pn-yours' : 'pn-pencil', { gone: c.event.valid === false }]"
          :data-citing="c.event.eventId"
        >
          <p class="meta">
            <span :class="['pn-sign', human(c.event.speaker) ? 'pn-sign--ink' : 'pn-sign--pencil']" aria-hidden="true" />
            <b class="pn-who" :style="{ '--who': who?.color(c.event.speaker) }">{{ who?.short(c.event.speaker) ?? c.event.speaker }}</b>
            <span v-if="!human(c.event.speaker) && modelOf(c.event.speaker)" class="model" :title="`Model ${modelOf(c.event.speaker)}`">{{ shortModel(c.event.speaker) }}</span>
            <span class="kind">{{ c.event.kind }}</span>
            <VerifyMark v-if="!c.citation.quote" :status="c.citation.status" />
            <EventRef :ids="[c.event.eventId]" :label="c.event.eventId" />
          </p>
          <p class="text"><SeatText :text="c.event.text" :speaker="c.event.speaker" /></p>
          <PCite v-if="c.citation.quote" class="cited" :quote="c.citation.quote" :status="c.citation.status" :citation="c.citation" />
          <p v-if="c.event.valid === false" class="hint">Withdrawn.</p>
          <PButton v-if="actions && !closed" size="sm" variant="ghost" @click="emit('compose', 'challenge', c.event)">Challenge</PButton>
        </li>
      </ul>
    </section>

    <section v-if="facts.cruxes.length" class="block" aria-label="Disagreement">
      <h3 class="pn-label"><span class="diamond" aria-hidden="true">◆</span> Disagreement <span class="n">{{ facts.cruxes.length }}</span></h3>
      <ul class="list">
        <li v-for="c in facts.cruxes" :key="c.id" class="item crux pn-pencil">
          <p class="text"><SeatText :text="c.text" :speaker="c.speaker" /></p>
          <ul v-if="c.camps.length" class="camps">
            <li v-for="camp in c.camps" :key="camp.participantId" class="camp">
              <span class="pn-who" :style="{ '--who': who?.color(camp.participantId) }">{{ who?.short(camp.participantId) ?? camp.participantId }}</span>
              <PScoreCell size="sm" :value="camp.value" :min="camp.min" :max="camp.max" />
            </li>
          </ul>
          <EventRef v-if="c.events.length" :ids="c.events" :label="c.events.length === 1 ? c.events[0]! : `${c.events.length} events`" />
        </li>
      </ul>
    </section>

    <section v-if="links.length" class="block" aria-label="Claims and graph">
      <h3 class="pn-label">Claims and graph <span class="n">{{ links.length }}</span></h3>
      <ul class="list">
        <li v-for="l in links" :key="l.node.node_id" class="item pn-pencil" :class="{ active: l.node.node_id === node?.node_id }" :data-node-detail="l.node.node_id">
          <p class="meta">
            <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
            <span class="from">Paper analysis</span>
            <PBadge mono>{{ l.node.type }}</PBadge>
            <VerifyMark v-if="!l.node.verified" status="unverified" />
          </p>
          <p class="text">{{ l.node.label }}</p>
          <p v-if="l.node.detail" class="sub">{{ l.node.detail }}</p>
          <ul v-if="l.neighbors.length" class="edges">
            <li v-for="(n, i) in l.neighbors" :key="i">
              <span class="rel">{{ n.relation }}</span>
              <button type="button" class="link" :data-neighbor="n.node.node_id" @click="emit('node', n.node)">{{ n.node.label }}</button>
            </li>
          </ul>
        </li>
      </ul>
    </section>

    <section v-if="facts.findings.length" class="block" aria-label="Compliance">
      <h3 class="pn-label">Compliance <span class="n">{{ facts.findings.length }}</span></h3>
      <ul class="list">
        <li v-for="(f, i) in facts.findings" :key="i" class="item pn-pencil">
          <p class="meta">
            <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
            <b>{{ checkLabel(f.check) }}</b>
            <span class="from">intake check</span>
          </p>
          <p class="text">{{ f.finding.note }}</p>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.passage-panel {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-4);
  min-width: 0;
}

.detail {
  padding: 0;
}

/* The passage in hand is the paper itself: a slip of the page, light in either theme. */
.head {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-4);
  color-scheme: light;
}

.quote {
  margin: 0;
  max-height: 13.5em;
  overflow-y: auto;
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-read);
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.where,
.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.where {
  color: var(--pn-text-faint);
  font: 400 var(--pn-text-xs) var(--pn-font);
  overflow-wrap: anywhere;
}

.by {
  color: var(--pn-text-muted);
  font-weight: 550;
}

.loc,
.n,
.model {
  font: 400 12px var(--pn-font-mono);
}

.sec {
  flex-basis: 100%;
}

/* What you can do here is yours: an ink-grounded row of plain verbs. */
.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-1) var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-3) var(--pn-space-3);
  border-radius: var(--pn-radius-md);
  background: var(--pn-ink-ground);
}

.you {
  flex-basis: 100%;
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-ink);
  font: 600 var(--pn-label-size) / 1.6 var(--pn-font);
}

.hint {
  flex-basis: 100%;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.block,
.list {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.block {
  padding-top: var(--pn-space-2);
}

.block > .pn-label {
  display: flex;
  align-items: center;
  gap: var(--pn-space-1);
  margin: 0;
  color: var(--pn-text);
}

.list,
.camps,
.edges {
  display: flex;
  margin: 0;
  padding: 0;
  list-style: none;
}

.item {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  min-width: 0;
  padding: var(--pn-space-3);
}

.item.pn-pencil {
  padding-left: calc(var(--pn-edge) + var(--pn-space-3));
}

/* A person cited it, so it reads in ink. */
.item.ink {
  padding-left: calc(var(--pn-space-3) + 3px);
  box-shadow:
    inset 3px 0 0 var(--pn-ink),
    inset 0 0 0 1px var(--pn-border);
}

.item.gone .text {
  color: var(--pn-text-faint);
  text-decoration: line-through;
}

.item.active {
  box-shadow: inset 0 0 0 1px var(--pn-ink-line);
}

.model {
  overflow: hidden;
  max-width: 16ch;
  color: var(--pn-text-faint);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.text,
.sub {
  font-size: var(--pn-text-sm);
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.sub,
.pn-pencil .text {
  color: var(--pn-pencil-text);
}

.diamond {
  color: var(--pn-signal);
}

.camps {
  flex-wrap: wrap;
  gap: var(--pn-space-1) var(--pn-space-2);
}

.camp,
.edges li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 var(--pn-space-1);
}

.camp {
  gap: 6px;
  font-size: var(--pn-text-sm);
}

.edges {
  flex-direction: column;
  font-size: var(--pn-text-sm);
}

.kind,
.from,
.rel,
.n {
  color: var(--pn-text-faint);
}

.link {
  min-height: 40px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-ink);
  font: 400 var(--pn-text-sm) var(--pn-font);
  text-align: left;
  cursor: pointer;
  overflow-wrap: anywhere;
}

.link:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}
</style>
