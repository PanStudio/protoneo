<script setup lang="ts">
// The run at a glance: each protocol step with its turns as one-line rows,
// and the citation check tally. Clicking a turn opens its detail.
import { computed } from 'vue'
import PStatus from '../ui/PStatus.vue'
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
const total = computed(() => tally.value.verified + tally.value.unverified + tally.value.other)
const TURN_KINDS: Record<string, string> = { assess: 'assesses', respond: 'responds', synthesize: 'synthesizes', vote: 'votes', moderate: 'moderates', write: 'writes', interview: 'answers a question' }
</script>

<template>
  <nav class="rail pn-dense" aria-label="Steps and turns">
    <p v-if="!steps.length" class="pn-faint">Steps appear here once the run starts.</p>
    <section v-for="step in steps" :key="step.stepIndex" class="step">
      <div class="head">
        <span class="n pn-mono">{{ step.stepIndex + 1 }}</span>
        <b>{{ phaseName(step) || 'Step' }}</b>
        <PStatus class="st" :status="step.status" />
      </div>
      <button
        v-for="{ turn: t, count } in rows(step)"
        :key="t.turnId"
        type="button"
        :class="['turn', { on: selected === t.turnId, bad: t.status === 'failed' || t.status === 'rejected' }]"
        @click="$emit('open', t.turnId)"
      >
        <span class="dot" :style="{ background: roster.color(t.participantId) }" />
        <span class="who" :style="{ color: roster.color(t.participantId) }">{{ roster.short(t.participantId) }}</span>
        <span class="pn-faint kind">{{ TURN_KINDS[t.kind] ?? t.kind }}<template v-if="count > 1"> ×{{ count }}</template></span>
        <span v-if="t.status === 'running'" class="live">speaking</span>
        <span v-else-if="t.status === 'failed' || t.status === 'rejected'" class="fail">{{ t.violations.length ? `${t.violations.length} violations` : 'failed' }}</span>
        <span v-else-if="t.status === 'accepted' || t.status === 'completed'" class="ok" aria-label="accepted">✓</span>
        <span v-else-if="t.status === 'awaiting_human'" class="wait">your turn</span>
        <span v-else class="pn-faint">{{ t.status.replace(/_/g, ' ') }}</span>
      </button>
    </section>
    <section v-if="total" class="meter" aria-label="Citation checks">
      <span class="pn-label">Quoted evidence</span>
      <div class="bar">
        <span class="v" :style="{ flex: tally.verified }" />
        <span class="u" :style="{ flex: tally.unverified }" />
        <span class="o" :style="{ flex: tally.other }" />
      </div>
      <div class="legend">
        <span class="okc">{{ tally.verified }} verified</span>
        <span v-if="tally.unverified" class="warnc">{{ tally.unverified }} failed the check</span>
        <span v-if="tally.other" class="pn-faint">{{ tally.other }} not checked</span>
      </div>
    </section>
  </nav>
</template>

<style scoped>
.rail {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.step {
  padding: 8px 0;
  border-bottom: 1px solid var(--pn-border);
}

.head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}

.head b::first-letter {
  text-transform: uppercase;
}

.n {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.st {
  margin-left: auto;
  text-transform: none;
  font-size: var(--pn-text-xs);
}

.turn {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  padding: 4px 6px 4px 16px;
  border: 0;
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
  box-shadow: inset 2px 0 0 var(--pn-text);
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex: none;
}

.who {
  font-weight: 600;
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
}

.ok {
  color: var(--pn-ok);
}

.meter {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: 12px;
}

.bar {
  display: flex;
  gap: 2px;
  height: 7px;
}

.v {
  background: var(--pn-ok);
}

.u {
  background: var(--pn-danger);
}

.o {
  background: var(--pn-border);
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  font-size: var(--pn-text-xs);
}

.okc {
  color: var(--pn-ok);
}

.warnc {
  color: var(--pn-danger);
}
</style>
