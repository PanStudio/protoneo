<script setup lang="ts">
// The run's state in one line, then why it stopped if it did. A live run shows
// the machines at work (phase, step, time spent); a finished one states its
// outcome; a stopped one leads with the stop in people words and keeps the raw
// code folded underneath. Controls sit at the end of the line.
// With `decision` (a run on its own page) the outcome is the page's decision
// bar instead: your move, the machines', the stop, or done and what next.
import { computed } from 'vue'
import type { RunAction, RunStore } from '../stores/run'
import PButton from '../ui/PButton.vue'
import PDecision from '../ui/PDecision.vue'
import PStatus from '../ui/PStatus.vue'
import PWorking from '../ui/PWorking.vue'
import { runMove, type RunMoveGo } from '../ui/move'
import { formatDuration, formatTokens } from '../ui/status'
import { elapsedSeconds, runWords, stopReasonText } from './display'
import RunControls from './RunControls.vue'
import { citationTally, phaseName } from './speaking'

const props = defineProps<{
  s: RunStore
  live: boolean
  controls: boolean
  phaseNow: { index: number; total: number; name: string } | null
  /** Lead with the page's decision bar. */
  decision?: boolean
  /** Turns waiting on you, with what each asks. */
  waiting?: readonly { title: string; step: string | null }[]
  /** The page already flags the stop, so this says why without a second alarm. */
  quietStop?: boolean
}>()
const emit = defineEmits<{ action: [action: RunAction]; go: [to: 'answer' | 'record'] }>()

// The stream's state in words: anything but "Live" means the page may be behind.
const CONNECTION_WORDS: Record<string, string> = {
  open: 'Live',
  connecting: 'Connecting…',
  reconnecting: 'Reconnecting · showing what arrived',
  closed: 'Not live · showing what arrived',
  unauthorized: 'Signed out · sign in to follow',
}

const status = computed(() => props.s.runStatus)
const working = computed(() => status.value === 'running' || status.value === 'queued')
const usage = computed(() => props.s.run?.usage ?? {})
const tokens = computed(() => Number(usage.value.total_tokens))
const wall = computed(() => elapsedSeconds(props.s.run))
const turnTime = computed(() => {
  const t = Number(usage.value.wall_seconds)
  return Number.isFinite(t) && t > 0 ? `From start to finish. The turns took ${formatDuration(t)} between them.` : 'From start to finish'
})
const words = computed(() => runWords(status.value, props.s.run?.error, props.s.feed.stopReason ?? props.s.run?.stopReason))
const completedNote = computed(() => {
  if (status.value !== 'completed') return ''
  const raw = props.s.feed.stopReason ?? props.s.run?.stopReason
  return raw ? stopReasonText(raw).replace(/^Completed\.\s*/, '').trim() : ''
})
/** Where a stopped run was when it stopped: "step 2, moderated debate". */
const stoppedAt = computed(() => {
  const i = props.s.steps.findIndex((x) => x.status === 'interrupted' || x.status === 'failed')
  return i < 0 ? '' : `In step ${i + 1}, ${phaseName(props.s.steps[i]!)}`
})
/** The stop section below says why, so the line does not say it again. */
const stopShown = computed(() => !!props.s.run?.error && !props.decision)
const workLabel = computed(() => (props.phaseNow?.name ? `At work on the ${props.phaseNow.name}` : 'The panel is at work'))
const workPhase = computed(() => (props.phaseNow ? `Step ${props.phaseNow.index} of ${props.phaseNow.total}` : null))

const move = computed(() => {
  if (!props.decision) return null
  const t = citationTally(props.s.ledger)
  return runMove({
    status: status.value,
    waiting: props.waiting ?? [],
    phaseNow: props.phaseNow,
    stoppedAt: stoppedAt.value,
    words: words.value,
    turns: props.s.steps.reduce((n, step) => n + step.turns.length, 0),
    quotes: { verified: t.verified, checked: t.verified + t.unverified },
    completedNote: completedNote.value,
  })
})

function act(to: RunMoveGo): void {
  if (to === 'start' || to === 'resume') emit('action', to)
  else emit('go', to)
}
</script>

<template>
  <header class="head">
    <PDecision v-if="move" :state="move.state" :eyebrow="move.eyebrow" :step="move.step" :title="move.title" class="decision">
      <p>{{ move.why }}</p>
      <details v-if="s.run?.error" class="raw">
        <summary>What the system reported</summary>
        <code class="pn-mono">{{ s.run.error }}</code>
      </details>
      <template v-if="move.go" #primary>
        <PButton
          :variant="move.state === 'waiting' ? 'primary' : 'secondary'"
          :icon-right="move.go.id === 'answer' || move.go.id === 'record' ? 'down' : undefined"
          :icon="move.go.id === 'start' || move.go.id === 'resume' ? 'play' : undefined"
          :loading="(move.go.id === 'start' || move.go.id === 'resume') && s.pendingAction === move.go.id"
          @click="act(move.go.id)"
        >
          {{ move.go.label }}
        </PButton>
      </template>
    </PDecision>
    <div :class="['line', { quiet: move }]">
      <PWorking v-if="working" :label="workLabel" :phase="workPhase" :since="s.run?.startedAt ?? null" inline />
      <PStatus v-else-if="!move && !stopShown" :status="status" :label="!status && !s.run ? 'Loading run…' : words.label" />
      <span v-if="!working && wall" class="fact pn-num" :title="turnTime">{{ move || stopShown ? `Ran for ${formatDuration(wall)}` : formatDuration(wall) }}</span>
      <span v-if="Number.isFinite(tokens) && tokens > 0" class="fact pn-num">{{ formatTokens(tokens) }} tokens</span>
      <span v-if="live && !s.isTerminal" class="conn" :data-state="s.connection">{{ CONNECTION_WORDS[s.connection] ?? s.connection }}</span>
      <span v-if="completedNote && !move" class="fact">{{ completedNote }}</span>
      <span class="grow" />
      <RunControls v-if="controls" :status="status" :pending="s.pendingAction" @action="emit('action', $event)" />
    </div>

    <section v-if="stopShown" :class="['stop', { quiet: quietStop }]" role="status">
      <p class="eyebrow">
        <span v-if="!quietStop" class="sign" aria-hidden="true" />{{ quietStop ? 'Why it stopped' : 'Stopped' }}<template v-if="stoppedAt"> · {{ stoppedAt }}</template>
      </p>
      <h2 class="why">{{ words.sentence ?? 'The run stopped on an error.' }}</h2>
      <p class="kept">Everything recorded before it is kept below.</p>
      <details class="raw">
        <summary>What the system reported</summary>
        <code class="pn-mono">{{ s.run?.error }}</code>
      </details>
    </section>
    <p v-if="s.actionError" class="pn-error" role="alert">That did not go through. {{ s.actionError.message }}</p>
  </header>
</template>

<style scoped>
.head {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-4);
  padding-bottom: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.fact {
  color: var(--pn-text-faint);
}

.grow {
  flex: 1;
}

/* Under the decision the line keeps only the facts and the controls. */
.line.quiet {
  padding-bottom: var(--pn-space-2);
}

.line.quiet:not(:has(> :not(.grow))) {
  display: none;
}

.decision p {
  margin: 0;
}

.decision .raw {
  margin-top: var(--pn-space-2);
}

.conn {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.conn[data-state='open'] {
  color: var(--pn-ok);
}

.conn[data-state='reconnecting'],
.conn[data-state='closed'],
.conn[data-state='unauthorized'] {
  color: var(--pn-warn);
}

.stop {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-width: 960px;
  padding: var(--pn-space-4) var(--pn-space-5) var(--pn-space-4) calc(var(--pn-space-5) + 4px);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  box-shadow: inset 0 0 0 1px var(--pn-border);
}

.stop::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 5px;
  border-radius: var(--pn-radius-md) 0 0 var(--pn-radius-md);
  background: var(--pn-danger);
}

.eyebrow {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  color: var(--pn-danger);
}

.sign {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--pn-danger);
}

/* Under a page that already shows the stop: the reason as a margin note. */
.stop.quiet {
  padding: 0 0 0 var(--pn-space-4);
  border-left: 2px solid var(--pn-border-strong);
  border-radius: 0;
  background: none;
  box-shadow: none;
}

.stop.quiet::before {
  content: none;
}

.stop.quiet .eyebrow {
  color: var(--pn-text-faint);
}

.why {
  font-size: var(--pn-text-lg);
  font-weight: 600;
  line-height: 1.3;
  text-wrap: balance;
}

.kept {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.raw summary {
  cursor: pointer;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.raw code {
  display: block;
  margin-top: var(--pn-space-1);
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
  color: var(--pn-text-muted);
}
</style>
