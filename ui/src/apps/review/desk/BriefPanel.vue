<script setup lang="ts">
// The paper's brief, five minutes before the pages: the problem, what it claims
// to contribute, how, what it found and what it admits. It is a machine's
// reading, so it is a note in the margin, in pencil, signed; every line rests on
// a quote the paper was checked to hold and opens it on the page. A line whose
// quote failed is not shown, only counted. j and k walk the lines.
import { computed, nextTick, reactive, ref } from 'vue'
import { localityOf } from '../../../kernel/reading/locality'
import type { Span } from '../../../kernel/source/adapters'
import { readable } from '../../../kernel/source/printed'
import { useSourceStore } from '../../../kernel/stores/source'
import { useSystemStore } from '../../../kernel/stores/system'
import PButton from '../../../kernel/ui/PButton.vue'
import PProvenance from '../../../kernel/ui/PProvenance.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { formatWhen } from '../../../kernel/ui/status'
import { composeBrief, numberRuns, retitledAs, titleSpanOf, type BriefLine, type BriefPart } from './brief'
import { useBriefProblem } from './briefProblem'
import type { PaperAnalysis } from './layers'

const props = defineProps<{
  sourceId: string
  analysis: PaperAnalysis | null
  analysisError: string | null
  spans: readonly Span[]
  /** The span in hand: the line resting on it is the current one. */
  held: string | null
  /** The brief is in view: only then is the paper asked what problem it solves. */
  shown: boolean
  /** The title the paper was submitted under; the brief says so when its PDF is titled otherwise. */
  submitted?: string | null
}>()
const emit = defineEmits<{ span: [spanId: string, quote: string]; ask: [] }>()

const PHASE: Record<string, string> = { reading: 'Reading the paper', thinking: 'Thinking', writing: 'Writing', verifying: 'Checking quotes' }

const root = ref<HTMLElement | null>(null)
const order = computed(() => new Map(props.spans.map((s, i) => [s.spanId, i])))
const pageOf = (spanId: string) => props.spans.find((s) => s.spanId === spanId)?.locator.page ?? null
const brief = computed(() => composeBrief(props.analysis, order.value, props.spans))
const problem = useBriefProblem(() => props.sourceId, () => props.shown, pageOf)
const reader = computed(() => problem.store.value)

const opened = reactive(new Set<BriefPart>())
const picked = ref<string | null>(null)

const source = computed(() => useSourceStore(props.sourceId))
const retitled = computed(() => retitledAs(props.submitted, source.value.source?.title))
const titleSpan = computed(() => (retitled.value ? titleSpanOf(props.spans, retitled.value) : null))
const titled = computed(() => !props.submitted || source.value.status === 'ready' || source.value.status === 'error')

// Painted once, when what it rests on has answered, so nothing below moves as the parts arrive.
const ready = computed(() => (!!props.analysis || !!props.analysisError) && problem.settled.value && titled.value)

const system = useSystemStore()
void system.loadSummary()
const prov = computed(() => {
  const a = props.analysis
  if (a?.status !== 'done') return null
  return { model: a.model, where: localityOf(a.model, system.lineup?.roles ?? []), when: a.finished_at ? formatWhen(a.finished_at) : null }
})

const state = computed(() => {
  const a = props.analysis
  if (props.analysisError) return `Could not read the paper’s analysis: ${props.analysisError}`
  if (!a || a.status === 'done') return a && !brief.value ? 'The analysis found nothing it could rest on a quote.' : null
  if (a.status === 'none') return 'No analysis has run on this paper, so there is no more to the brief yet.'
  if (a.status === 'failed') return 'The analysis failed, so there is no more to the brief.'
  const done = a.stages.filter((s) => s.status === 'done').length
  return `The rest of the brief follows the analysis, at step ${Math.min(done + 1, a.stages.length)} of ${a.stages.length}.`
})

const sections = computed(() =>
  (brief.value?.sections ?? []).map((s) => ({ ...s, lines: opened.has(s.id) ? [...s.lead, ...s.more].sort(byPaper) : s.lead })),
)
const byPaper = (a: BriefLine, b: BriefLine) => (order.value.get(a.spanId) ?? 0) - (order.value.get(b.spanId) ?? 0)
const walk = computed(() => [...problem.lines.value, ...sections.value.flatMap((s) => s.lines)])
const current = computed(() => {
  const at = walk.value.find((l) => l.nodeId === picked.value)
  return at && at.spanId === props.held ? at.nodeId : (walk.value.find((l) => l.spanId === props.held)?.nodeId ?? null)
})
const left = computed(() => (brief.value?.dropped ?? 0) + problem.left.value)
const live = computed(() => reader.value.live)
const draft = computed(() => live.value?.draft.filter((d) => d.trim()) ?? [])

function open(line: BriefLine): void {
  picked.value = line.nodeId
  emit('span', line.spanId, line.quote)
}

const toggle = (id: BriefPart) => void (opened.has(id) ? opened.delete(id) : opened.add(id))

/** The next line in the brief, opened on the page; false at either end. */
function step(dir: 1 | -1): boolean {
  const lines = walk.value
  const at = lines.findIndex((l) => l.nodeId === current.value)
  const next = lines[at === -1 ? (dir > 0 ? 0 : lines.length - 1) : at + dir]
  if (!next) return false
  open(next)
  void nextTick(() => root.value?.querySelector(`[data-line="${CSS.escape(next.nodeId)}"]`)?.scrollIntoView({ block: 'nearest' }))
  return true
}

defineExpose({ step })
</script>

<template>
  <div ref="root" class="brief-panel">
    <PSkeleton v-if="!ready" :lines="9" />
    <template v-else>
      <p v-if="retitled" class="retitled">
        <span>The PDF’s own title differs from the one submitted:</span>
        <button v-if="titleSpan" type="button" class="own" title="Show it on the first page" @click="emit('span', titleSpan.spanId, titleSpan.text)">{{ retitled }}</button>
        <cite v-else class="own">{{ retitled }}</cite>
      </p>
      <header class="slip">
        <PProvenance who="Paper brief" :model="prov?.model ?? reader.info?.model ?? null" :where="prov?.where ?? null" :when="prov?.when ?? null" />
        <p class="lede">
          <template v-if="brief">About {{ brief.minutes }} min. </template>Every line rests on a quote checked against the paper. Open one to see it on the page.
        </p>
      </header>

      <div class="pn-note note">
        <section class="part" aria-labelledby="brief-problem">
          <h3 id="brief-problem" class="pn-note-head">The problem</h3>
          <div v-if="live" class="live" aria-live="polite">
            <p class="phase"><span class="nib" aria-hidden="true" />{{ live.phase ? PHASE[live.phase] : 'Asking the reader' }}</p>
            <p v-for="(d, i) in draft" :key="i" class="draft">{{ d }}</p>
            <p v-if="draft.length" class="unchecked">Draft. Quotes are checked when it finishes.</p>
          </div>
          <p v-else-if="reader.status === 'unavailable'" class="quiet">No reader is set up, so the brief cannot ask the paper what it sets out to solve.</p>
          <p v-else-if="reader.status === 'error'" class="quiet bad">Could not ask the paper: {{ reader.error }}</p>
          <p v-else-if="reader.askError" class="quiet bad">{{ reader.askError }} <PButton size="sm" variant="ghost" icon="refresh" @click="problem.again">Ask again</PButton></p>
          <p v-else-if="problem.last.value && problem.last.value.status !== 'complete'" class="quiet">
            {{ problem.last.value.status === 'answering' ? 'Still answering in another window.' : 'The answer stopped before it finished.' }}
            <PButton v-if="problem.last.value.status !== 'answering'" size="sm" variant="ghost" icon="refresh" @click="problem.again">Ask again</PButton>
          </p>
          <p v-else-if="problem.last.value && !problem.lines.value.length" class="quiet">The reader’s answer did not hold up against the paper.</p>
          <ol v-if="!live && problem.lines.value.length" class="lines">
            <li v-for="l in problem.lines.value" :key="l.nodeId">
              <button type="button" class="line prose" :data-line="l.nodeId" :aria-current="current === l.nodeId ? 'true' : undefined" :title="`“${l.quote}”`" @click="open(l)">
                <span class="text"><span class="head">{{ l.head }}</span></span>
                <span v-if="l.page !== null" class="page">p. {{ l.page }}</span>
              </button>
            </li>
          </ol>
        </section>

        <p v-if="state" class="quiet state">{{ state }}</p>

        <section v-for="s in sections" :key="s.id" class="part" :aria-labelledby="`brief-${s.id}`">
          <h3 :id="`brief-${s.id}`" class="pn-note-head">{{ s.title }}</h3>
          <ol class="lines">
            <li v-for="l in s.lines" :key="l.nodeId">
              <button type="button" class="line" :data-line="l.nodeId" :aria-current="current === l.nodeId ? 'true' : undefined" :title="`“${l.quote}”`" @click="open(l)">
                <span class="text">
                  <span class="head"><template v-for="(r, i) in numberRuns(readable(l.head))" :key="i"><b v-if="r.number" :class="['n', { absent: l.unstated.some((u) => r.text.includes(u)) }]">{{ r.text }}</b><template v-else>{{ r.text }}</template></template><span v-if="l.versus" class="vs"> vs {{ l.versus }}</span></span>
                  <span v-if="l.detail" class="detail">{{ readable(l.detail) }}</span>
                  <span v-if="l.unstated.length" class="unstated">The paper does not state <b>{{ l.unstated.join(', ') }}</b>.</span>
                </span>
                <span v-if="l.page !== null" class="page">p. {{ l.page }}</span>
              </button>
            </li>
          </ol>
          <PButton v-if="s.more.length" class="more" size="sm" variant="ghost" :icon="opened.has(s.id) ? undefined : 'down'" :aria-expanded="opened.has(s.id)" @click="toggle(s.id)">
            {{ opened.has(s.id) ? 'Fewer' : `${s.more.length} more` }}
          </PButton>
        </section>
      </div>

      <footer class="foot">
        <p v-if="left">{{ left }} {{ left === 1 ? 'line was' : 'lines were' }} left out: {{ left === 1 ? 'its quote is' : 'their quotes are' }} not in the paper.</p>
        <p>Something it leaves out? <PButton size="sm" variant="ghost" icon="chat" @click="emit('ask')">Ask the paper</PButton></p>
      </footer>
    </template>
  </div>
</template>

<style scoped>
.brief-panel {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}

/* A fact of the submission, in ink: the brief's pencil starts below it. */
.retitled {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  margin: 0;
  padding: 2px 0 2px var(--pn-space-3);
  border-left: 2px solid var(--pn-warn);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.45;
}

.own {
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.35 var(--pn-font-source);
  text-align: start;
  text-decoration: underline dotted var(--pn-border-strong);
  text-underline-offset: 3px;
}

button.own { cursor: pointer; }
button.own:hover { text-decoration-color: currentColor; }

.slip {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-radius: var(--pn-radius);
  background: var(--pn-pencil-ground);
}

.lede {
  margin: 0;
  color: var(--pn-pencil-text);
  font-size: var(--pn-text-xs);
  line-height: 1.4;
}

.note {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  --note-gutter: var(--pn-space-3);
}

.part {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  min-width: 0;
}

.part > .pn-note-head {
  margin: 0 0 2px;
}

.lines {
  display: flex;
  flex-direction: column;
  margin: 0 0 0 calc(-1 * var(--note-gutter));
  padding: 0;
  list-style: none;
}

.line {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: var(--pn-space-3);
  width: 100%;
  padding: 6px var(--pn-space-2) 6px var(--note-gutter);
  border: 0;
  border-radius: 0 var(--pn-radius) var(--pn-radius) 0;
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.4 var(--pn-font);
  text-align: left;
  cursor: pointer;
  transition: background var(--pn-dur-1) var(--pn-ease);
}

.line:hover {
  background: var(--pn-pencil-ground);
}

/* The line in hand is yours: an ink rule over the note's pencil one. */
.line[aria-current='true'] {
  background: var(--pn-pencil-ground);
  box-shadow: inset 3px 0 0 var(--pn-ink);
}

.text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  overflow-wrap: anywhere;
}

.head {
  font-weight: 550;
}

.prose .head {
  font-weight: 400;
}

/* Proportional figures: in this face a tabular point is as wide as a digit. */
.n {
  font-weight: 650;
}

.vs {
  color: var(--pn-text-muted);
  font-weight: 400;
}

.detail {
  color: var(--pn-text-muted);
}

.n.absent { text-decoration: underline dotted var(--pn-warn) 2px; text-underline-offset: 3px; }
.unstated { color: var(--pn-text-muted); font-size: var(--pn-text-xs); }
.unstated b { color: var(--pn-text); font-weight: 600; text-decoration: underline dotted var(--pn-warn) 2px; text-underline-offset: 3px; }

.page {
  padding-top: 2px;
  color: var(--pn-text-faint);
  font: 400 var(--pn-text-xs) / 1.4 var(--pn-font-mono);
  white-space: nowrap;
}

.more {
  align-self: flex-start;
  margin-left: calc(-1 * var(--pn-space-2));
  color: var(--pn-text-muted);
}

.quiet {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.quiet.bad {
  color: var(--pn-danger);
  overflow-wrap: anywhere;
}

.live {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  /* Room for three sentences while they arrive, so the parts below hold still. */
  min-height: 9lh;
  color: var(--pn-pencil-text);
  font-size: var(--pn-text-sm);
  line-height: 1.4;
}

.live p {
  margin: 0;
}

.phase {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.nib {
  width: 14px;
  height: 3px;
  border-radius: 2px;
  background: var(--pn-hatch);
}

@media (prefers-reduced-motion: no-preference) {
  .nib { animation: pn-brief-nib 1.4s var(--pn-ease) infinite alternate; }
  @keyframes pn-brief-nib { from { opacity: 0.35; } }
}

.unchecked {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.foot {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding-top: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.foot p {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-1);
  margin: 0;
}
</style>
