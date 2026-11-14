<script setup lang="ts">
// One exchange with a machine (spec 09): what it proposes, who wrote it and on
// which model, what it stands on, how sure it is, and what you do with it. It is
// drawn in pencil on tracing paper until you act; accepting it inks the edge.
// Long words fold after `lines` lines and open on demand, so a page of exchanges
// scans as a list, never a wall. Your action row is the only ink on it.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import PConfidence, { type ConfidenceLevel } from './PConfidence.vue'
import PGrounding from './PGrounding.vue'
import PProvenance, { type Where } from './PProvenance.vue'

export type ExchangeState = 'idle' | 'loading' | 'streaming' | 'error' | 'stale' | 'accepted' | 'edited' | 'rejected'

const props = withDefaults(
  defineProps<{
    /** What it is, for screen readers and the folded summary: "Proposal", "Answer", "Turn". */
    kind?: string
    state?: ExchangeState
    who?: string | null
    model?: string | null
    where?: Where | null
    cost?: string | null
    when?: string | null
    title?: string | null
    /** Quote-check statuses of its citations; the `quotes` slot lists them. */
    statuses?: readonly (string | null | undefined)[] | null
    /** Show the quotes under the grounding line instead of folding them. */
    quotesOpen?: boolean
    confidence?: number | null
    level?: ConfidenceLevel | null
    confidenceLabel?: string
    /** Lines shown before the words fold; 0 never folds. */
    lines?: number
    /** Streaming phase, e.g. "Checking quotes". */
    phase?: string | null
    error?: string | null
    /** Why it is stale, e.g. "Written before your last edit". */
    staleNote?: string | null
    dense?: boolean
  }>(),
  {
    kind: 'Proposal',
    state: 'idle',
    who: null,
    model: null,
    where: null,
    cost: null,
    when: null,
    title: null,
    statuses: null,
    confidence: null,
    level: null,
    confidenceLabel: undefined,
    lines: 8,
    phase: null,
    error: null,
    staleNote: null,
  },
)

const VERDICT: Partial<Record<ExchangeState, string>> = {
  accepted: 'Accepted by you',
  edited: 'Edited by you',
  rejected: 'Set aside by you',
  stale: 'Out of date',
}
const verdict = computed(() => VERDICT[props.state] ?? null)
const working = computed(() => props.state === 'streaming' || props.state === 'loading')
const inked = computed(() => props.state === 'accepted' || props.state === 'edited')
const sure = computed(() => props.confidence !== null || props.level !== null || props.confidenceLabel !== undefined)
const label = computed(() => [props.kind, props.who ? `from ${props.who}` : null].filter(Boolean).join(' '))

const body = ref<HTMLElement | null>(null)
const open = ref(false)
const overflowing = ref(false)
const bodyId = useId()
const folds = computed(() => props.lines > 0 && props.state !== 'streaming')
let observer: ResizeObserver | null = null
function measure(): void {
  const el = body.value
  overflowing.value = !!el && folds.value && el.scrollHeight > el.clientHeight + 4
}
onMounted(() => {
  if (typeof ResizeObserver !== 'undefined' && body.value) {
    observer = new ResizeObserver(() => !open.value && measure())
    observer.observe(body.value)
  }
  measure()
})
watch(() => props.state, () => void nextTick(measure))
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <article
    :class="['pn-x', 'pn-pencil', `is-${state}`, { 'is-working': working, 'is-inked': inked, dense }]"
    :aria-label="label"
    :aria-busy="working || undefined"
  >
    <header class="top">
      <PProvenance :who="who" :model="model" :where="where" :cost="cost" :when="when" />
      <span v-if="verdict" class="verdict">{{ verdict }}</span>
      <span v-if="$slots.aside" class="aside"><slot name="aside" /></span>
    </header>
    <h3 v-if="title" class="title">{{ title }}</h3>

    <div v-if="state === 'loading'" class="skel" aria-hidden="true"><i /><i /><i /></div>
    <p v-else-if="state === 'error'" class="err" role="alert">{{ error ?? 'This did not come through.' }}</p>
    <template v-else>
      <div
        :id="bodyId"
        ref="body"
        :class="['body', { folded: folds && !open, cut: folds && !open && overflowing, 'pn-caret': state === 'streaming' }]"
        :style="{ '--lines': lines }"
      >
        <slot />
      </div>
      <button v-if="overflowing || open" type="button" class="more" :aria-expanded="open" :aria-controls="bodyId" @click="open = !open">
        {{ open ? 'Fold' : 'Read all' }}
      </button>
    </template>
    <p v-if="state === 'streaming' && phase" class="phase">{{ phase }}…</p>
    <p v-if="state === 'stale' && staleNote" class="stale">{{ staleNote }}</p>
    <div v-if="$slots.note" class="note"><slot name="note" /></div>

    <footer v-if="statuses || sure || $slots.actions" class="foot">
      <div v-if="statuses || sure" class="evidence">
        <PGrounding v-if="statuses" :statuses="statuses" :open="quotesOpen"><slot v-if="$slots.quotes" name="quotes" /></PGrounding>
        <PConfidence v-if="sure" :value="confidence" :level="level" :label="confidenceLabel" />
      </div>
      <div v-if="$slots.actions" class="acts" role="group" :aria-label="`Your action on this ${kind.toLowerCase()}`"><slot name="actions" /></div>
    </footer>
  </article>
</template>

<style scoped>
.pn-x {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  min-width: 0;
  padding-block: var(--pn-space-3) var(--pn-space-3);
  padding-right: var(--pn-space-4);
  transition:
    background-color var(--pn-dur-2) var(--pn-ease),
    box-shadow var(--pn-dur-2) var(--pn-ease),
    opacity var(--pn-dur-2) var(--pn-ease);
}

.pn-x:hover {
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.pn-x:focus-within {
  box-shadow: inset 0 0 0 1px var(--pn-border-strong);
}

.dense {
  padding-block: var(--pn-space-2);
  gap: var(--pn-space-1);
}

/* Provenance takes the room and wraps inside it; the verdict and aside hold its first line. */
.top {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-auto-columns: max-content;
  grid-auto-flow: column;
  align-items: baseline;
  column-gap: var(--pn-space-3);
  min-width: 0;
}

.verdict {
  font-size: var(--pn-text-xs);
  font-weight: 650;
  color: var(--pn-ink);
}

.is-stale .verdict,
.is-rejected .verdict {
  color: var(--pn-text-muted);
}

.aside {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
}

.title {
  font-size: var(--pn-text-md);
  font-weight: 600;
  line-height: 1.35;
  text-wrap: pretty;
}

.body {
  position: relative;
  font-size: var(--pn-text-read);
  line-height: 1.6;
  color: var(--pn-text);
  max-width: var(--pn-measure);
  text-wrap: pretty;
}

.body :deep(p + p) {
  margin-top: 0.7em;
}

.dense .body {
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.folded {
  max-height: calc(var(--lines) * 1.6em);
  overflow: hidden;
}

/* The fade says "there is more"; words that fit are not faded. */
.folded.cut {
  mask-image: linear-gradient(to bottom, #000 calc(100% - 2.4em), transparent);
}

.dense .folded {
  max-height: calc(var(--lines) * 1.5em);
}

.more {
  align-self: flex-start;
  padding: 2px 0;
  border: 0;
  background: none;
  font: inherit;
  font-size: var(--pn-text-xs);
  font-weight: 600;
  color: var(--pn-ink);
  cursor: pointer;
  text-decoration: underline;
  text-decoration-thickness: 1px;
  text-underline-offset: 3px;
}

.phase,
.stale {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.stale {
  padding: 4px 8px;
  border-radius: var(--pn-radius);
  background: var(--pn-hatch-soft);
  color: var(--pn-text-muted);
}

.err {
  font-size: var(--pn-text-sm);
  color: var(--pn-danger);
}

.is-error::before {
  background: var(--pn-danger);
}

.is-rejected {
  opacity: 0.66;
}

.is-rejected .body {
  max-height: 3.2em;
  overflow: hidden;
  mask-image: linear-gradient(to bottom, #000 40%, transparent);
}

.skel {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-block: 4px;
}

.skel i {
  height: 10px;
  border-radius: 2px;
  background: var(--pn-hatch-soft);
}

.skel i:last-child {
  width: 62%;
}

.note:empty {
  display: none;
}

.foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2) var(--pn-space-4);
  margin-top: var(--pn-space-1);
  padding-top: var(--pn-space-2);
  border-top: 1px dashed var(--pn-pencil-line);
}

.evidence {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-4);
  min-width: 0;
}

.acts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  margin-left: auto;
}

.is-inked .foot {
  border-top-style: solid;
  border-top-color: var(--pn-border);
}

/* Paper cannot unfold: every reply prints whole. */
@media print {
  .body {
    max-height: none !important;
    overflow: visible !important;
    mask-image: none !important;
  }

  .more {
    display: none;
  }
}
</style>
