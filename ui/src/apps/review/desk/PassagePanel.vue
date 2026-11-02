<script setup lang="ts">
// Everything about the passage in hand: the words, who cited them and whether the
// quote held, what the panel disputes here, the analysis anchored here and any
// compliance finding. Sections with nothing to say are absent.
import { computed } from 'vue'
import EventRef from '../../../kernel/record/EventRef.vue'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { Roster } from '../../../kernel/run/display'
import type { ObjectEntry, ReferenceEntry, Span } from '../../../kernel/source/adapters'
import type { PassageSelection } from '../../../kernel/source/layers'
import SourceInspector from '../../../kernel/source/SourceInspector.vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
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
const section = computed(() => first.value?.locator.sectionPath.join(' / ') ?? '')
const detail = computed(() => !!props.object || !!props.reference)
const empty = computed(() => !props.passage && !detail.value && !props.node)
const links = computed(() => props.facts.nodes.map((n) => ({ node: n, neighbors: neighbors(n, props.analysis) })))
const soleTarget = computed(() => (props.facts.citing.length === 1 ? props.facts.citing[0]!.event : null))
</script>

<template>
  <div class="passage-panel">
    <PEmpty v-if="empty" title="Nothing selected" icon="document">Select text on the page, or pick a mark or an item from the list.</PEmpty>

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
    <section v-else-if="quote && !composing" class="head">
      <blockquote class="quote">“{{ quote }}”</blockquote>
      <p class="where">
        <span v-if="page !== null">Page {{ page }}</span>
        <span v-if="section">{{ section }}</span>
      </p>
    </section>
    <p v-else-if="passage && !composing" class="where">This text sits outside every parsed span.</p>

    <div v-if="actions && passage && !composing" class="actions">
      <PButton @click="emit('compose', 'question', null)">Ask</PButton>
      <PButton :disabled="closed" @click="emit('compose', 'challenge', soleTarget)">Challenge</PButton>
      <PButton :disabled="closed" @click="emit('compose', 'note', null)">Note</PButton>
      <p v-if="closed" class="hint">The run has finished, so you can only ask.</p>
    </div>
    <slot name="composer" />

    <section v-if="facts.citing.length" class="block" aria-label="Who cited it">
      <h3 class="pn-label">Who cited it</h3>
      <ul class="list">
        <li v-for="c in facts.citing" :key="`${c.event.eventId}:${c.citation.quote}`" class="item" :class="{ gone: c.event.valid === false }" :data-citing="c.event.eventId">
          <p class="meta">
            <b :style="{ color: who?.color(c.event.speaker) }">{{ who?.short(c.event.speaker) ?? c.event.speaker }}</b>
            <span class="kind">{{ c.event.kind }}</span>
            <VerifyMark :status="c.citation.status" />
            <EventRef :ids="[c.event.eventId]" :label="c.event.eventId" />
          </p>
          <p class="text">{{ c.event.text }}</p>
          <p v-if="c.event.valid === false" class="hint">Withdrawn.</p>
          <PButton v-if="actions && !closed" variant="ghost" @click="emit('compose', 'challenge', c.event)">Challenge</PButton>
        </li>
      </ul>
    </section>

    <section v-if="facts.cruxes.length" class="block" aria-label="Disagreement">
      <h3 class="pn-label signal">Disagreement</h3>
      <ul class="list">
        <li v-for="c in facts.cruxes" :key="c.id" class="item crux">
          <p class="text signal">{{ c.text }}</p>
          <ul v-if="c.camps.length" class="camps">
            <li v-for="camp in c.camps" :key="camp.participantId" class="camp">
              <span :style="{ color: who?.color(camp.participantId) }">{{ who?.short(camp.participantId) ?? camp.participantId }}</span>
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
  padding: var(--pn-space-3);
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

.quote {
  margin: 0;
  max-height: 16em;
  overflow-y: auto;
  font-family: var(--pn-font-read);
  font-style: italic;
  font-size: var(--pn-read-size);
  line-height: var(--pn-read-lead);
  overflow-wrap: anywhere;
}

.where {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--pn-space-2);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
  overflow-wrap: anywhere;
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
  gap: var(--pn-space-1);
  padding-top: var(--pn-space-2);
  border-top: 1px solid var(--pn-border);
}

.signal {
  color: var(--pn-signal);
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
}

.item.gone .text {
  color: var(--pn-text-faint);
  text-decoration: line-through;
}

.item.active {
  padding-left: var(--pn-space-2);
  border-left: 2px solid var(--pn-accent);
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
