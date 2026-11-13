<script setup lang="ts">
// Everything about the passage in hand: the words, who cited them and whether the
// quote held, what the panel disputes here, the analysis anchored here and any
// compliance finding. Sections with nothing to say are absent.
import { computed } from 'vue'
import PassageHints from '../../../kernel/reading/PassageHints.vue'
import EventRef from '../../../kernel/record/EventRef.vue'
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
    <section v-else-if="quote && !composing" class="head pn-own--source">
      <p class="where">
        <span class="by">Paper</span>
        <span v-if="page !== null" class="loc">p. {{ page }}</span>
        <span v-if="section" class="sec">{{ section }}</span>
      </p>
      <blockquote class="quote">{{ quote }}</blockquote>
    </section>
    <p v-else-if="passage && !composing" class="where">This text sits outside every parsed span.</p>

    <div v-if="actions && passage && !composing" class="actions">
      <PButton size="sm" icon="chat" @click="emit('compose', 'question', null)">Ask</PButton>
      <PButton size="sm" :disabled="closed" @click="emit('compose', 'challenge', soleTarget)">Challenge</PButton>
      <PButton size="sm" :disabled="closed" @click="emit('compose', 'note', null)">Note</PButton>
      <p v-if="closed" class="hint">The run has finished, so you can only ask.</p>
    </div>
    <slot name="composer" />

    <section v-if="facts.citing.length" class="block" aria-label="Who cited it">
      <h3 class="pn-label">Who cited it</h3>
      <ul class="list">
        <li v-for="c in facts.citing" :key="`${c.event.eventId}:${c.citation.quote}`" class="item" :class="{ gone: c.event.valid === false }" :data-citing="c.event.eventId">
          <p class="meta">
            <b class="pn-who" :style="{ '--who': who?.color(c.event.speaker) }">{{ who?.short(c.event.speaker) ?? c.event.speaker }}</b>
            <span class="kind">{{ c.event.kind }}</span>
            <VerifyMark :status="c.citation.status" />
            <EventRef :ids="[c.event.eventId]" :label="c.event.eventId" />
          </p>
          <p class="text">{{ c.event.text }}</p>
          <p v-if="c.event.valid === false" class="hint">Withdrawn.</p>
          <PButton v-if="actions && !closed" size="sm" variant="ghost" @click="emit('compose', 'challenge', c.event)">Challenge</PButton>
        </li>
      </ul>
    </section>

    <section v-if="facts.cruxes.length" class="block" aria-label="Disagreement">
      <h3 class="pn-label"><span class="diamond" aria-hidden="true">◆</span> Disagreement</h3>
      <ul class="list">
        <li v-for="c in facts.cruxes" :key="c.id" class="item crux">
          <p class="text">{{ c.text }}</p>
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
      <h3 class="pn-label">Claims and graph</h3>
      <ul class="list">
        <li v-for="l in links" :key="l.node.node_id" class="item" :class="{ active: l.node.node_id === node?.node_id }" :data-node-detail="l.node.node_id">
          <p class="meta">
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
      <h3 class="pn-label">Compliance</h3>
      <ul class="list">
        <li v-for="(f, i) in facts.findings" :key="i" class="item">
          <p class="meta"><b>{{ checkLabel(f.check) }}</b></p>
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

.head {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

/* The passage in hand is the paper's own words: roman serif behind its double hairline. */
.quote {
  margin: 0;
  max-height: 13.5em;
  overflow-y: auto;
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-read);
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.where {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-2);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
}

.by {
  color: var(--pn-text-muted);
  font-weight: 550;
  font-stretch: 92%;
}

.loc {
  font: 400 12px var(--pn-font-mono);
}

.sec {
  flex-basis: 100%;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-1) var(--pn-space-2);
}

.hint {
  flex-basis: 100%;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.block {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding-top: var(--pn-space-2);
}

.block > .pn-label {
  padding-bottom: var(--pn-space-1);
  border-bottom: 1px solid var(--pn-border-strong);
  color: var(--pn-text);
}

.list {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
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
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.item.crux {
  border-left: 3px solid var(--pn-signal);
}

.item.gone .text {
  color: var(--pn-text-faint);
  text-decoration: line-through;
}

.item.active {
  border-color: var(--pn-accent);
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.kind {
  color: var(--pn-text-faint);
}

.text {
  font-size: var(--pn-text-sm);
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.sub {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  overflow-wrap: anywhere;
}

.diamond {
  color: var(--pn-signal);
}

.camps {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-1) var(--pn-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.camp {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--pn-text-sm);
}

.edges {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-sm);
}

.edges li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 var(--pn-space-1);
}

.rel {
  color: var(--pn-text-faint);
}

.link {
  min-height: 40px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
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
