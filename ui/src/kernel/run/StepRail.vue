<script setup lang="ts">
// The run's route, drawn down the side in the route's language: machine steps
// are pencil circles, steps that wait on a person are ink diamonds, the step
// waiting on you breathes. Under each step, one line per turn (series dots
// only, never series-colored text). Clicking a turn opens its detail.
import { OFF_ROUTE, type LedgerEntry } from './adapters'
import { turnVerb, type Roster } from './display'
import type { TimelineStep } from './feed'
import QuoteMeter from './QuoteMeter.vue'
import { phaseName } from './speaking'

const props = withDefaults(
  defineProps<{
    steps: readonly TimelineStep[]
    roster: Roster
    ledger: readonly LedgerEntry[]
    selected: string | null
    /** Phases the run has not reached yet, drawn dashed. */
    ahead?: readonly { name: string; gate: boolean }[]
    /** The run ended, so the phases ahead were never reached. */
    stopped?: boolean
  }>(),
  { ahead: () => [], stopped: false },
)
defineEmits<{ open: [turnId: string] }>()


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
  waiting: 'Waiting on you',
  running: 'At work',
  failed: 'Stopped here',
  partial: 'Done, with gaps',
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

const cap = (raw: string) => raw.charAt(0).toUpperCase() + raw.slice(1)

function stepTitle(step: TimelineStep): string {
  return cap(phaseName(step) || 'Step')
}

function stepFacts(step: TimelineStep): string {
  const n = step.turns.length
  return n ? `${n} ${n === 1 ? 'turn' : 'turns'}` : ''
}
</script>

<template>
  <nav class="rail pn-dense" aria-label="Steps and turns">
    <p class="pn-eyebrow">The route</p>
    <p v-if="!steps.length" class="pn-faint empty">Steps appear here once the run starts.</p>
    <ol class="stops">
      <li
        v-for="step in steps"
        :key="step.stepIndex"
        :class="['stop', `is-${stepState(step)}`, { human: stepHuman(step) }]"
        :aria-current="stepState(step) === 'running' || stepState(step) === 'waiting' ? 'step' : undefined"
      >
        <span :class="['pip', { 'pn-waiting-ring': stepState(step) === 'waiting' }]" aria-hidden="true" />
        <div class="say">
          <p class="name">
            <template v-if="step.stepIndex !== OFF_ROUTE"><span class="n pn-num">{{ step.stepIndex + 1 }}</span>{{ ' ' }}</template>{{ stepTitle(step) }}
          </p>
          <p class="state">
            {{ STATE_WORDS[stepState(step)] }}<template v-if="stepFacts(step)"> · {{ stepFacts(step) }}</template>
          </p>
          <ul class="turns">
            <li v-for="{ turn: t, count } in rows(step)" :key="t.turnId">
              <button
                type="button"
                :class="['turn', { on: selected === t.turnId, bad: t.status === 'failed' || t.status === 'rejected' }]"
                :aria-current="selected === t.turnId ? 'true' : undefined"
                @click="$emit('open', t.turnId)"
              >
                <span class="dot" :style="{ background: roster.color(t.participantId) }" aria-hidden="true" />
                <span class="said">
                  <span class="who">{{ roster.short(t.participantId) }}</span>
                  <span class="kind">{{ turnVerb(t.kind) }}<template v-if="count > 1"> ×{{ count }}</template></span>
                </span>
                <span v-if="t.status === 'running' && t.waitingFor" class="sig" :title="`Waiting for ${t.waitingFor}`">waiting</span>
                <span v-else-if="t.status === 'running'" class="sig live">speaking</span>
                <span v-else-if="t.status === 'failed' || t.status === 'rejected'" class="sig fail">{{
                  t.violations.length ? `${t.violations.length} ${t.violations.length === 1 ? 'violation' : 'violations'}` : 'stopped'
                }}</span>
                <span v-else-if="t.status === 'accepted' || t.status === 'completed'" class="sig ok" aria-label="accepted">✓</span>
                <span v-else-if="t.status === 'awaiting_human'" class="sig wait">Your turn</span>
                <span v-else class="sig">{{ t.status === 'interrupted' ? 'cut off' : t.status.replace(/_/g, ' ') }}</span>
              </button>
            </li>
          </ul>
        </div>
      </li>
      <li v-for="(p, i) in ahead" :key="`ahead-${i}`" :class="['stop', 'is-ahead', { human: p.gate }]">
        <span class="pip" aria-hidden="true" />
        <div class="say">
          <p class="name">{{ cap(p.name) }}</p>
          <p class="state">{{ stopped ? 'Not reached' : p.gate ? 'Checkpoint ahead' : 'Ahead' }}</p>
        </div>
      </li>
    </ol>

    <QuoteMeter :ledger="ledger" />
  </nav>
</template>

<style scoped>
.rail {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  container: rail / inline-size;
}

.empty {
  font-size: var(--pn-text-sm);
}

.stops {
  margin: 0;
  padding: 0;
  list-style: none;
}

/* Each stop: a pip in a 16px lane, the line down to the next stop in the same lane. */
.stop {
  position: relative;
  display: grid;
  grid-template-columns: 16px minmax(0, 1fr);
  gap: var(--pn-space-3);
  padding-bottom: var(--pn-space-4);
}

.stop:not(:last-child)::before {
  content: '';
  position: absolute;
  top: 18px;
  bottom: 2px;
  left: 7px;
  border-left: 1.5px dashed var(--pn-pencil-line);
}

.stop.is-done::before,
.stop.is-partial::before {
  border-left-style: solid;
  border-left-color: var(--pn-graphite);
}

.pip {
  width: 12px;
  height: 12px;
  margin: 4px 2px 0;
  border-radius: 50%;
  box-shadow: inset 0 0 0 1.5px var(--pn-pencil-line);
  background: var(--pn-bg);
}

.human .pip {
  width: 11px;
  height: 11px;
  margin: 4px 2.5px 0;
  border-radius: 2px;
  transform: rotate(45deg);
  box-shadow: inset 0 0 0 1.5px var(--pn-ink-line);
}

.is-done .pip,
.is-partial .pip {
  background: var(--pn-graphite);
  box-shadow: none;
}

.human.is-done .pip,
.human.is-partial .pip {
  background: var(--pn-ink);
}

.is-running .pip {
  background: var(--pn-hatch-fine);
  background-size: 6px 6px;
  box-shadow: inset 0 0 0 1.5px var(--pn-graphite);
}

.is-waiting .pip {
  background: var(--pn-bg);
  box-shadow: inset 0 0 0 2.5px var(--pn-ink);
}

.is-ahead .pip,
.human.is-ahead .pip {
  background: transparent;
  box-shadow: none;
  border: 1.5px dashed var(--pn-pencil-line);
}

.human.is-ahead .pip {
  border-color: var(--pn-ink-line);
}

.is-ahead .name {
  font-weight: 500;
  color: var(--pn-text-muted);
}

.is-failed .pip {
  background: var(--pn-danger);
  box-shadow: none;
}

.say {
  min-width: 0;
}

.name {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
  font-weight: 650;
  line-height: 1.3;
}

.n {
  font-size: var(--pn-text-xs);
  font-weight: 500;
  color: var(--pn-text-faint);
}

.is-waiting .name {
  color: var(--pn-ink);
}

.state {
  margin-bottom: var(--pn-space-1);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.is-waiting .state {
  font-weight: 650;
  color: var(--pn-ink);
}

.is-failed .state {
  color: var(--pn-danger);
}

.is-partial .state {
  color: var(--pn-warn);
}

.turns {
  margin: 0;
  padding: 0;
  list-style: none;
}

.turn {
  display: flex;
  align-items: baseline;
  gap: 7px;
  width: 100%;
  min-height: var(--pn-control-height-sm);
  margin-left: -8px;
  padding: 2px 8px;
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  font: inherit;
  font-size: var(--pn-text-sm);
  text-align: left;
  cursor: pointer;
  color: var(--pn-text);
}

.turn:hover {
  background: var(--pn-surface-muted);
}

.turn.on {
  background: var(--pn-surface-muted);
  box-shadow: inset 2px 0 0 var(--pn-ink);
}

.dot {
  width: 7px;
  height: 7px;
  flex: none;
  border-radius: 50%;
}

/* A wide rail keeps the kind beside the name, wrapping only an outsize one under it. */
.said {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  column-gap: 7px;
  padding-block: 2px;
  line-height: 1.3;
}

/* A side rail too narrow for "Experimental assesses" stacks every turn the way a
   step stacks its name over its state, so one wrapped row doesn't leave the rest
   ragged: the name takes the whole line, the kind and its state share the next. */
@container rail (max-width: 300px) {
  .turn {
    display: grid;
    grid-template-columns: 7px minmax(0, 1fr) auto;
    grid-template-areas: 'dot who who' '. kind sig';
    gap: 0 7px;
    padding-block: 4px;
  }

  .said {
    display: contents;
  }

  .dot {
    grid-area: dot;
  }

  .who {
    grid-area: who;
    line-height: 1.3;
  }

  .kind {
    grid-area: kind;
    line-height: 1.3;
  }

  .sig {
    grid-area: sig;
  }
}

.who {
  font-weight: 600;
}

.kind {
  white-space: nowrap;
  color: var(--pn-text-faint);
}

.sig {
  flex: none;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.live {
  color: var(--pn-graphite);
  font-weight: 600;
}

.wait {
  color: var(--pn-ink);
  font-weight: 650;
}

.fail {
  color: var(--pn-danger);
  font-weight: 500;
  white-space: nowrap;
}

.ok {
  color: var(--pn-ok);
}
</style>
