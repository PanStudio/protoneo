<script setup lang="ts">
// The run at a glance: each protocol step with its PStageRail-style bar,
// owner mark, one-line turn rows (series dots only, never series-colored text)
// and the quote match tally. Clicking a turn opens its detail.
import { computed } from 'vue'
import type { LedgerEntry } from './adapters'
import type { Roster } from './display'
import type { TimelineStep } from './feed'
import { citationTally, phaseName } from './speaking'

const props = defineProps<{ steps: readonly TimelineStep[]; roster: Roster; ledger: readonly LedgerEntry[]; selected: string | null }>()
defineEmits<{ open: [turnId: string] }>()

const tally = computed(() => citationTally(props.ledger))

// Consecutive turns by the same participant and kind fold into one row.
function rows(step: TimelineStep): { turn: TimelineStep['turns'][number]; count: number }[] {
  const out: { turn: TimelineStep['turns'][number]; count: number }[] = []
  for (const t of step.turns) {
    const last = out[out.length - 1]
    if (last && last.turn.participantId === t.participantId && last.turn.kind === t.kind && t.status === last.turn.status) last.count++
    else out.push({ turn: t, count: 1 })
  }
  return out
}

type StepState = 'done' | 'partial' | 'running' | 'waiting' | 'failed' | 'queued'
const STATE_WORDS: Record<StepState, string> = {
  waiting: 'Waiting for you',
  running: 'Running',
  failed: 'Stopped',
  partial: 'Partial',
  done: 'Done',
  queued: 'Queued',
}

// A step that finished with a failed turn is partial, not done and not stopped.
function stepState(step: TimelineStep): StepState {
  if (step.turns.some((t) => t.status === 'awaiting_human')) return 'waiting'
  if (step.status === 'running' || step.turns.some((t) => t.status === 'running')) return 'running'
  const finished = step.status === 'completed' || step.status === 'accepted'
  const turnFailed = step.turns.some((t) => t.status === 'failed')
  if (step.status === 'failed' || step.status === 'interrupted' || (turnFailed && !finished)) return 'failed'
  if (finished) return turnFailed ? 'partial' : 'done'
  return 'queued'
}

function stepHuman(step: TimelineStep): boolean {
  return step.turns.some((t) => props.roster.human?.(t.participantId) || t.status === 'awaiting_human')
}

function stepTitle(step: TimelineStep): string {
  const raw = phaseName(step) || 'Step'
  return raw.charAt(0).toUpperCase() + raw.slice(1)
}

const checkedQuotes = computed(() => tally.value.verified + tally.value.unverified)
const totalQuotes = computed(() => checkedQuotes.value + tally.value.other)
const TURN_KINDS: Record<string, string> = {
  assess: 'assesses',
  respond: 'responds',
  synthesize: 'synthesizes',
  vote: 'votes',
  moderate: 'moderates',
  write: 'writes',
  interview: 'answers a question',
}
</script>

<template>
  <nav class="rail pn-dense" aria-label="Steps and turns">
    <p v-if="!steps.length" class="pn-faint">Steps appear here once the run starts.</p>
    <section v-for="step in steps" :key="step.stepIndex" :class="['step', `is-${stepState(step)}`, { 'by-human': stepHuman(step) }]">
      <span :class="['step-bar', { 'pn-march': stepState(step) === 'running' }]" aria-hidden="true" />
      <div class="head">
        <span class="owner" aria-hidden="true" />
        <span class="n pn-mono pn-num">{{ step.stepIndex + 1 }}</span>
        <b>{{ stepTitle(step) }}</b>
        <span class="st pn-faint">{{ STATE_WORDS[stepState(step)] }}</span>
      </div>
      <button
        v-for="{ turn: t, count } in rows(step)"
        :key="t.turnId"
        type="button"
        :class="['turn', { on: selected === t.turnId, bad: t.status === 'failed' || t.status === 'rejected' }]"
        @click="$emit('open', t.turnId)"
      >
        <span class="dot" :style="{ background: roster.color(t.participantId) }" aria-hidden="true" />
        <span class="who">{{ roster.short(t.participantId) }}</span>
        <span class="pn-faint kind">{{ TURN_KINDS[t.kind] ?? t.kind }}<template v-if="count > 1"> ×{{ count }}</template></span>
        <span v-if="t.status === 'running'" class="live">speaking</span>
        <span v-else-if="t.status === 'failed' || t.status === 'rejected'" class="fail">{{ t.violations.length ? `${t.violations.length} ${t.violations.length === 1 ? 'violation' : 'violations'}` : 'stopped' }}</span>
        <span v-else-if="t.status === 'accepted' || t.status === 'completed'" class="ok" aria-label="accepted">✓</span>
        <span v-else-if="t.status === 'awaiting_human'" class="wait">Waiting for you</span>
        <span v-else class="pn-faint">{{ t.status === 'interrupted' ? 'cut off' : t.status.replace(/_/g, ' ') }}</span>
      </button>
    </section>

    <section v-if="totalQuotes" class="meter" aria-label="Quote checks">
      <span class="pn-label">Quotes checked</span>
      <div class="bar">
        <span class="v" :style="{ flex: tally.verified }" />
        <span class="u" :style="{ flex: tally.unverified }" />
        <span class="o" :style="{ flex: tally.other }" />
      </div>
      <div class="legend pn-num">
        <span v-if="checkedQuotes" class="okc">{{ tally.verified }} of {{ checkedQuotes }} quotes match</span>
        <span v-if="tally.unverified" class="warnc">{{ tally.unverified }} not matched</span>
        <span v-if="tally.other" class="pn-faint">{{ tally.other }} not checked</span>
      </div>
    </section>
  </nav>
</template>

<style scoped>
.rail {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.step {
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-2);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.step-bar {
  display: block;
  height: 4px;
  margin-bottom: var(--pn-space-2);
  border-radius: 2px;
  background-color: var(--pn-border);
}

.is-done .step-bar {
  background: var(--pn-text-faint);
}

.is-running .step-bar {
  height: 6px;
  margin-top: -1px;
  margin-bottom: calc(var(--pn-space-2) - 1px);
  background-color: transparent;
  outline: 1px solid var(--pn-own-panel);
  outline-offset: -1px;
}

.is-waiting .step-bar {
  background: var(--pn-own-you);
}

.is-waiting.step {
  border-color: var(--pn-text);
}

.is-failed .step-bar {
  background: var(--pn-danger);
}

.is-partial .step-bar {
  background: linear-gradient(90deg, var(--pn-text-faint) 70%, var(--pn-warn) 70%);
}

.head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
}

.owner {
  width: 7px;
  height: 7px;
  flex: none;
  border-radius: 1px;
  background: var(--pn-hatch-fine);
}

.by-human .owner {
  background: var(--pn-own-you);
}

.n {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.st {
  margin-left: auto;
  font-size: var(--pn-text-xs);
}

.is-waiting .st {
  color: var(--pn-text);
  font-weight: 600;
}

.turn {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  min-height: var(--pn-control-height-sm);
  padding: 4px 8px 4px 12px;
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  font: inherit;
  text-align: left;
  cursor: pointer;
  color: var(--pn-text);
}

.turn:hover,
.turn.on {
  background: var(--pn-surface-muted);
}

.turn.on {
  box-shadow: inset 2px 0 0 var(--pn-own-you);
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex: none;
}

.who {
  font-weight: 600;
  color: var(--pn-text);
}

.kind {
  flex: 1;
}

.live {
  color: var(--pn-accent);
  font-weight: 500;
}

.wait {
  color: var(--pn-warn);
  font-weight: 600;
}

.fail {
  color: var(--pn-danger);
  font-weight: 500;
  white-space: nowrap;
}

.ok {
  color: var(--pn-ok);
}

.meter {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: var(--pn-space-3);
}

.bar {
  display: flex;
  gap: 2px;
  height: 5px;
  border-radius: 2px;
  overflow: hidden;
}

.v {
  background: var(--pn-ok);
}

.u {
  background: var(--pn-warn);
}

.o {
  background: var(--pn-border);
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
}

.okc {
  color: var(--pn-ok);
}

.warnc {
  color: var(--pn-warn);
}
</style>
