<script setup lang="ts">
// One question and the reader's answer. While it streams, the draft is plain
// words under the phase; only the final answer shows citations, and each quote
// carries its check. "Does not say" is an answer, set apart so it reads as one.
import { computed } from 'vue'
import PCite from '../record/PCite.vue'
import VerifyMark from '../record/VerifyMark.vue'
import { useSourceNoun } from '../record/verify'
import PButton from '../ui/PButton.vue'
import POwn from '../ui/POwn.vue'
import type { LiveExchange } from './exchange'
import ReadingText from './ReadingText.vue'
import type { Anchor, Citation, ReaderExchange, ReaderPhase } from './types'

const props = defineProps<{
  exchange: ReaderExchange | null
  live?: LiveExchange | null
  spanInfo: (spanId: string) => { page: number | null; label: string } | null
}>()
const emit = defineEmits<{ span: [spanId: string]; event: [eventId: string]; again: [question: string, anchor: Anchor]; stop: [] }>()
const noun = useSourceNoun()

const PHASE: Record<ReaderPhase, string> = { reading: 'Reading', thinking: 'Thinking', writing: 'Writing', verifying: 'Checking quotes' }

const question = computed(() => props.live?.question ?? props.exchange?.question ?? '')
const anchor = computed<Anchor>(() => props.live?.anchor ?? props.exchange?.anchor ?? { span_ids: [] })
const answer = computed(() => (props.live && !props.live.finished ? null : (props.exchange?.answer ?? null)))
const asked = computed(() => {
  const first = anchor.value.span_ids[0]
  if (!first) return undefined
  const info = props.spanInfo(first)
  return info?.page !== null && info?.page !== undefined ? `on p. ${info.page}` : 'on a passage'
})
// The reader refuses with one of two set sentences; "the supplied passages do
// not establish this" is a weaker claim than "the source does not say", so the
// room shows the reader's own words, naming the source the way the app does.
const unsaid = computed(() => {
  const said = answer.value?.unstated.trim()
  if (!said) return `The ${noun()} does not say.`
  const named = said.replace(/^the source\b/i, `The ${noun()}`)
  return /[.!?]$/.test(named) ? named : `${named}.`
})

function cite(c: Citation) {
  const info = c.span_id ? props.spanInfo(c.span_id) : null
  return {
    quote: c.quote,
    // A citation to a span that does not exist cannot have matching words.
    status: c.status === 'missing_span' ? 'unverified' : c.status,
    page: info?.page ?? null,
    span: c.event_id ? 'record' : (info?.label ?? null),
  }
}

function open(c: Citation): void {
  if (c.span_id) emit('span', c.span_id)
  else if (c.event_id) emit('event', c.event_id)
}
</script>

<template>
  <article class="exchange" :data-exchange="exchange?.exchange_id">
    <POwn by="you" label="You asked" :meta="asked">
      <q v-if="anchor.quote" class="about">{{ anchor.quote }}</q>
      <ReadingText class="question" :text="question" />
    </POwn>

    <div v-if="live && !live.finished" class="pn-own--panel live" aria-busy="true">
      <p class="phase" aria-live="polite">
        <span class="dot" aria-hidden="true" />{{ live.phase ? PHASE[live.phase] : 'Waiting' }}<template v-if="live.detail"> · {{ live.detail }}</template>
      </p>
      <p v-for="(r, i) in live.restarts" :key="i" class="restart">Started over: {{ r }}</p>
      <div v-if="live.draft.some((d) => d.trim())" class="draft">
        <ReadingText v-for="(d, i) in live.draft" :key="i" :text="d" />
        <p class="pn-faint unchecked">Draft. Quotes are checked when it finishes.</p>
      </div>
      <PButton size="sm" icon="stop" @click="emit('stop')">Stop</PButton>
    </div>

    <POwn v-else-if="answer" by="panel" label="Reader" :meta="exchange?.model ?? undefined">
      <div v-if="answer.coverage === 'not_stated'" class="unsaid">
        <strong>{{ unsaid }}</strong>
      </div>
      <div v-for="(p, i) in answer.paragraphs" :key="i" class="para" :class="{ loose: !p.grounded }">
        <ReadingText class="words" :text="p.text" />
        <div class="cites">
          <PCite v-for="(c, j) in p.citations" :key="j" v-bind="cite(c)" @open="open(c)" />
          <VerifyMark v-if="!p.citations.length" status="uncited" />
          <VerifyMark v-if="p.unsupported_numbers.length" status="verified" :numbers="p.unsupported_numbers" />
        </div>
      </div>
      <div v-if="answer.coverage === 'partial'" class="unsaid">
        <strong>Partly answered.</strong> {{ unsaid }}
      </div>
      <p v-if="!answer.grounded" class="loose-note">Some of this answer is not backed by a matching quote. Read the marked paragraphs against the {{ noun() }}.</p>
      <p class="pn-faint coverage">
        {{ answer.source_coverage }}<template v-if="answer.record_coverage"> · {{ answer.record_coverage }}</template>
        <template v-if="answer.attempts > 1"> · rewritten {{ answer.attempts - 1 }}× after a failed check</template>
      </p>
    </POwn>

    <div v-else-if="exchange?.status === 'failed'" class="end bad" role="alert">
      <p>The reader could not answer. {{ exchange.error }}</p>
      <PButton size="sm" @click="emit('again', question, anchor)">Ask again</PButton>
    </div>
    <div v-else-if="exchange?.status === 'interrupted'" class="end">
      <p>Stopped before the answer finished.</p>
      <PButton size="sm" @click="emit('again', question, anchor)">Ask again</PButton>
    </div>
    <p v-else-if="exchange?.status === 'answering'" class="pn-faint end">Still answering in another window.</p>
  </article>
</template>

<style scoped>
.exchange {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
}

.about {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  color: var(--pn-text-muted);
  font: italic 400 var(--pn-text-sm) / 1.45 var(--pn-font-source);
}

.question {
  font-size: var(--pn-text-md);
  font-weight: 500;
  line-height: 1.45;
}

.live {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--pn-space-2);
}

.phase {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.dot {
  width: 8px;
  height: 8px;
  background: var(--pn-own-panel);
  animation: pulse var(--pn-march) var(--pn-ease) infinite alternate;
}

@keyframes pulse {
  to {
    opacity: 0.25;
  }
}

@media (prefers-reduced-motion: reduce) {
  .dot {
    animation: none;
  }
}

.restart {
  margin: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

.draft {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
  line-height: 1.55;
}

.unchecked {
  margin: 0;
  font-size: var(--pn-text-sm);
}

.para {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding-block: var(--pn-space-1);
}

.para + .para {
  margin-top: var(--pn-space-2);
}

.para.loose {
  padding-left: var(--pn-space-2);
  border-left: 2px dashed var(--pn-warn);
}

.words {
  font-size: var(--pn-text-md);
  line-height: 1.6;
}

.cites {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

.unsaid {
  padding: var(--pn-space-2) var(--pn-space-3);
  border: 1px solid var(--pn-border-strong);
  font-size: var(--pn-text-md);
  line-height: 1.5;
}

.unsaid strong {
  display: block;
  font-weight: 600;
}

.loose-note {
  margin: 0;
  color: var(--pn-warn);
  font-size: var(--pn-text-sm);
}

.coverage {
  margin: 0;
  font-size: var(--pn-text-sm);
}

.end {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.end p {
  flex: 1;
  margin: 0;
}

.end.bad p {
  color: var(--pn-danger);
}
</style>
