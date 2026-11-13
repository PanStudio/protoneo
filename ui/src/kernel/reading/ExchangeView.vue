<script setup lang="ts">
// One question and the reader's answer. Your question is ink; the answer is a
// machine's exchange in pencil, signed with the seat, model, cost and time it
// carries. While it streams the draft is plain words under the phase; only the
// final answer cites, each quote numbered and checked against the source.
// "Does not say" is an answer, set apart so it reads as one.
import { computed, ref } from 'vue'
import PCite from '../record/PCite.vue'
import VerifyMark from '../record/VerifyMark.vue'
import { useSourceNoun } from '../record/verify'
import PButton from '../ui/PButton.vue'
import PExchange from '../ui/PExchange.vue'
import type { Where } from '../ui/PProvenance.vue'
import { answerCost, answerPassage, answerText, answerWhen, numberCites, type SpanInfo } from './answer'
import type { LiveExchange } from './exchange'
import ReadingText from './ReadingText.vue'
import type { Anchor, Citation, Passage, ReaderExchange, ReaderPhase } from './types'

const props = defineProps<{
  exchange: ReaderExchange | null
  live?: LiveExchange | null
  spanInfo: SpanInfo
  /** The reader seat's model, named while an answer streams and before it is stored. */
  model?: string | null
  /** Where that model runs, when the lineup says. */
  where?: Where | null
  /** The room takes a note on an answer's passage; off where there is no room to take it. */
  notable?: boolean
}>()
const emit = defineEmits<{ span: [spanId: string]; event: [eventId: string]; again: [question: string, anchor: Anchor]; stop: []; note: [passage: Passage] }>()
const noun = useSourceNoun()

const PHASE: Record<ReaderPhase, string> = { reading: 'Reading', thinking: 'Thinking', writing: 'Writing', verifying: 'Checking quotes' }

const question = computed(() => props.live?.question ?? props.exchange?.question ?? '')
const anchor = computed<Anchor>(() => props.live?.anchor ?? props.exchange?.anchor ?? { span_ids: [] })
const answer = computed(() => (props.live && !props.live.finished ? null : (props.exchange?.answer ?? null)))
const model = computed(() => props.exchange?.model ?? props.live?.exchange?.model ?? props.model ?? null)
const asked = computed(() => {
  const first = anchor.value.span_ids[0]
  if (!first) return `the whole ${noun()}`
  const info = props.spanInfo(first)
  return info?.page !== null && info?.page !== undefined ? `on p. ${info.page}` : 'on a passage'
})
const phase = computed(() => {
  const live = props.live
  if (!live) return null
  const word = live.phase ? PHASE[live.phase] : 'Waiting'
  return live.detail ? `${word} · ${live.detail}` : word
})
// The reader refuses with one of two stock sentences; "the supplied passages do
// not establish this" is a weaker claim than "the source does not say", so the
// room shows the reader's own words, naming the source the way the app does.
// Anything else in `unstated` is a failed check listed in `problems`, never shown as a refusal.
const STOCK = /^(the source does not say|the supplied passages do not establish this)\.?$/i
function refusal(text: string): string | null {
  const said = text.trim()
  return STOCK.test(said) ? sentence(said.replace(/^the source\b/i, `The ${noun()}`)) : null
}
const unsaid = computed(() => refusal(answer.value?.unstated ?? '') ?? `The ${noun()} does not say.`)
// While streaming, a claim in `unstated` is only draft words: the check will send it back.
const liveUnsaid = computed(() => (props.live ? refusal(props.live.unstated) : null))
const liveClaim = computed(() => (props.live && !liveUnsaid.value ? props.live.unstated.trim() : ''))
const liveParas = computed(() => props.live?.draft.some((d) => d.trim()) ?? false)

// A problem ends with its repair instruction to the model ("…; quote the words…"); the reader needs the finding.
const finding = (problem: string) => sentence(problem.split(';')[0] ?? problem)
const sentence = (text: string) => {
  const t = text.trim()
  return t ? `${t[0]!.toUpperCase()}${t.slice(1)}${/[.!?]$/.test(t) ? '' : '.'}` : t
}
// The kernel's own rewrites of the answer, named so nothing changes silently.
// The coverage just before says what the reader saw, which decides the wording.
const FLAGS: Record<string, string> = { refusal_normalized: 'refusal reworded to match what the reader saw' }
const coverage = computed(() => {
  const a = answer.value
  if (!a) return ''
  const parts = [a.source_coverage, a.record_coverage ? `record: ${a.record_coverage}` : null].filter((x): x is string => !!x)
  if (a.attempts > 1) parts.push(`rewritten ${a.attempts - 1}× after a failed check`)
  for (const flag of a.flags) parts.push(FLAGS[flag] ?? flag.replace(/_/g, ' '))
  const line = parts.join(' · ')
  return line && `${line[0]!.toUpperCase()}${line.slice(1)}`
})

const cites = computed(() => numberCites(answer.value, props.spanInfo))
// A refusal that cites nothing has nothing to check; an answer that cites nothing says so.
const statuses = computed(() => {
  const all = cites.value.flat().map((c) => c.view.status)
  return all.length || answer.value?.coverage !== 'not_stated' ? all : null
})

function open(c: Citation): void {
  if (c.span_id) emit('span', c.span_id)
  else if (c.event_id) emit('event', c.event_id)
}

const copied = ref(false)
async function copy(): Promise<void> {
  if (!answer.value) return
  try {
    await navigator.clipboard.writeText(answerText(question.value, answer.value, cites.value))
    copied.value = true
    setTimeout(() => (copied.value = false), 1600)
  } catch {
    copied.value = false
  }
}
</script>

<template>
  <article class="exchange" :data-exchange="exchange?.exchange_id">
    <div class="asked">
      <p class="by"><span class="pn-sign pn-sign--ink" aria-hidden="true" />You asked <span class="meta">{{ asked }}</span></p>
      <q v-if="anchor.quote" class="about">{{ anchor.quote }}</q>
      <ReadingText class="question" :text="question" />
    </div>

    <PExchange v-if="live && !live.finished" class="live" kind="Answer" state="streaming" who="Reader" :model="model" :where="where" :phase="phase" :lines="0">
      <p v-for="(r, i) in live.restarts" :key="i" class="restart">Started over: {{ r }}</p>
      <div v-if="liveParas || liveClaim || liveUnsaid" class="draft">
        <ReadingText v-for="(d, i) in live.draft" :key="i" :text="d" />
        <ReadingText v-if="liveClaim" :text="liveClaim" />
        <div v-if="liveUnsaid" class="unsaid">
          <template v-if="liveParas"><strong>Partly answered.</strong> {{ liveUnsaid }}</template>
          <strong v-else>{{ liveUnsaid }}</strong>
        </div>
        <p class="unchecked">Draft. {{ liveParas || liveClaim ? 'Quotes are checked' : 'Checked' }} when it finishes.</p>
      </div>
      <template #actions><PButton size="sm" icon="stop" @click="emit('stop')">Stop</PButton></template>
    </PExchange>

    <PExchange v-else-if="answer" kind="Answer" who="Reader" :model="model" :where="where" :cost="answerCost(exchange)" :when="answerWhen(exchange)" :statuses="statuses" :lines="14">
      <div v-if="answer.coverage === 'not_stated'" class="unsaid">
        <strong>{{ unsaid }}</strong>
      </div>
      <div v-for="(p, i) in answer.paragraphs" :key="i" class="para" :class="{ loose: !p.grounded }">
        <ReadingText class="words" :text="p.text" />
        <span v-if="cites[i]?.length || !p.citations.length || p.unsupported_numbers.length" class="refs">
          <button
            v-for="c in cites[i]"
            :key="c.n"
            type="button"
            :class="['ref', c.view.status]"
            :title="`“${c.view.quote}”`"
            :aria-label="`Quote ${c.n}: open it in the ${noun()}`"
            @click="open(c.citation)"
          >
            {{ c.n }}
          </button>
          <VerifyMark v-if="!p.citations.length" status="uncited" />
          <VerifyMark v-if="p.unsupported_numbers.length" status="verified" :numbers="p.unsupported_numbers" />
        </span>
        <p v-if="p.unverified_quotes.length" class="unquoted">
          Quoted, but not in its cited quotes: <template v-for="(q, j) in p.unverified_quotes" :key="j"><q>{{ q }}</q>{{ j < p.unverified_quotes.length - 1 ? ', ' : '' }}</template>
        </p>
      </div>
      <div v-if="answer.coverage === 'partial'" class="unsaid">
        <strong>Partly answered.</strong> {{ unsaid }}
      </div>
      <template v-if="cites.flat().length" #quotes>
        <div v-for="c in cites.flat()" :key="c.n" class="cite">
          <span class="n" aria-hidden="true">{{ c.n }}</span>
          <PCite v-bind="c.view" @open="open(c.citation)" />
        </div>
      </template>
      <template v-if="!answer.grounded || coverage" #note>
        <div v-if="!answer.grounded" class="loose-note" role="note">
          <p>Some of this answer is not backed by a matching quote. Read the marked paragraphs against the {{ noun() }}.</p>
          <ul v-if="answer.problems.length">
            <li v-for="(problem, i) in answer.problems" :key="i">{{ finding(problem) }}</li>
          </ul>
        </div>
        <p v-if="coverage" class="coverage">{{ coverage }}</p>
      </template>
      <template #actions>
        <PButton v-if="notable" size="sm" variant="ghost" icon="note" @click="emit('note', answerPassage(anchor, answer, spanInfo))">Note on it</PButton>
        <PButton size="sm" variant="ghost" icon="copy" @click="copy">{{ copied ? 'Copied' : 'Copy' }}</PButton>
        <PButton size="sm" variant="ghost" icon="refresh" @click="emit('again', question, anchor)">Ask again</PButton>
      </template>
    </PExchange>

    <PExchange v-else-if="exchange?.status === 'failed'" kind="Answer" state="error" who="Reader" :model="model" :when="answerWhen(exchange)" :error="`The reader could not answer. ${exchange.error ?? ''}`.trim()">
      <template #actions><PButton size="sm" icon="refresh" @click="emit('again', question, anchor)">Ask again</PButton></template>
    </PExchange>
    <PExchange v-else-if="exchange?.status === 'interrupted'" kind="Answer" who="Reader" :model="model" :when="answerWhen(exchange)" :lines="0">
      <p class="end">Stopped before the answer finished. Nothing it wrote was kept.</p>
      <template #actions><PButton size="sm" icon="refresh" @click="emit('again', question, anchor)">Ask again</PButton></template>
    </PExchange>
    <PExchange v-else-if="exchange?.status === 'answering'" kind="Answer" state="loading" who="Reader" :model="model" :when="answerWhen(exchange)">
      <template #note><p class="end">Still answering in another window.</p></template>
    </PExchange>
  </article>
</template>

<style scoped>
.exchange {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-4);
  border-radius: var(--pn-radius-md);
}

/* Your question: ink, on your raised ground. */
.asked {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  align-self: flex-end;
  max-width: min(100%, 52ch);
  padding: var(--pn-space-2) var(--pn-space-3) var(--pn-space-3);
  border-radius: var(--pn-radius-md);
  background: var(--pn-ink-ground);
  box-shadow: inset 0 0 0 1px var(--pn-ink-line);
}

.by {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  margin: 0;
  color: var(--pn-ink);
  font-size: var(--pn-text-xs);
  font-weight: 600;
}

.meta {
  color: var(--pn-text-muted);
  font-weight: 400;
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
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  font-weight: 550;
  line-height: 1.4;
  letter-spacing: -0.006em;
}

.restart {
  margin: 0 0 var(--pn-space-2);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

.draft {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  color: var(--pn-text-muted);
}

.para {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

.para + .para {
  margin-top: var(--pn-space-3);
}

.para.loose {
  padding-left: var(--pn-space-2);
  border-left: 2px dashed var(--pn-warn);
}

.refs {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}

/* A numbered quote, like a footnote mark: its number opens the words on the page. */
.ref {
  min-width: 22px;
  height: 22px;
  padding: 0 5px;
  border: 1px solid var(--pn-pencil-line);
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface);
  color: var(--pn-text-muted);
  font: 500 11px / 20px var(--pn-font-mono);
  cursor: pointer;
}

.ref:hover {
  border-color: var(--pn-border-strong);
  color: var(--pn-text);
}

.ref.unverified {
  border-color: var(--pn-warn);
  color: var(--pn-warn);
}

.cite {
  display: grid;
  grid-template-columns: 22px minmax(0, 1fr);
  gap: var(--pn-space-2);
  align-items: start;
}

.n {
  padding-top: 2px;
  color: var(--pn-text-faint);
  font: 500 11px / 1.4 var(--pn-font-mono);
  text-align: right;
}

.unsaid {
  padding: var(--pn-space-2) var(--pn-space-3);
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.para + .unsaid {
  margin-top: var(--pn-space-3);
}

.unsaid strong {
  display: block;
  font-weight: 600;
}

.draft .unsaid {
  border-style: dashed;
}

.unquoted {
  margin: 0;
  color: var(--pn-warn);
  font-size: var(--pn-text-sm);
}

.loose-note {
  padding: var(--pn-space-2) var(--pn-space-3);
  border-radius: var(--pn-radius);
  background: var(--pn-warn-soft);
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.loose-note p,
.loose-note ul {
  margin: 0;
}

.loose-note ul {
  padding: var(--pn-space-1) 0 0 var(--pn-space-4);
}

.coverage {
  margin: var(--pn-space-1) 0 0;
  color: var(--pn-text-faint);
  font: 400 11px / 1.45 var(--pn-font-mono);
}

.end,
.unchecked {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.unchecked {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}
</style>
