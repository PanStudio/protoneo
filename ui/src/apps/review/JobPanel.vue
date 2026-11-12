<script setup lang="ts">
// The panel's work on one review. While it runs, the live console; once it has
// spoken, the seats, the scores and what it concluded, then how it got there.
import { computed, reactive } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import type { CitationSelection, LedgerEntry } from '../../kernel/run/adapters'
import { roster } from '../../kernel/run/display'
import RunConsole from '../../kernel/run/RunConsole.vue'
import { phaseRanges } from '../../kernel/run/speaking'
import StanceChart from '../../kernel/run/StanceChart.vue'
import Timeline from '../../kernel/run/Timeline.vue'
import TurnDetailPanel from '../../kernel/run/TurnDetailPanel.vue'
import type { RunStore } from '../../kernel/stores/run'
import type { Job } from './api'
import PanelBoard from './desk/PanelBoard.vue'

const props = defineProps<{ job: Job; run: RunStore }>()
const emit = defineEmits<{ status: []; citation: [selection: CitationSelection] }>()

const who = computed(() => roster(props.run.participants))
const byTurn = computed(() => {
  const out: Record<string, LedgerEntry[]> = {}
  for (const e of props.run.ledger) if (e.turnId) (out[e.turnId] ??= []).push(e)
  return out
})
const lastSeq = computed(() => props.run.ledger.at(-1)?.seq ?? 0)
const phases = computed(() => phaseRanges(props.run.steps, byTurn.value, lastSeq.value))

const detail = reactive({ turnId: null as string | null, loading: false, error: null as string | null })
async function openTurn(turnId: string): Promise<void> {
  Object.assign(detail, { turnId, loading: true, error: null })
  try {
    await props.run.loadTurn(turnId)
  } catch (cause) {
    detail.error = cause instanceof ApiError ? cause.message : String(cause)
  } finally {
    detail.loading = false
  }
}
</script>

<template>
  <RunConsole v-if="!run.isTerminal" :run-id="job.runId" interventions gates-elsewhere @status="emit('status')" @citation="emit('citation', $event)" />
  <div v-else class="panel">
    <PanelBoard :run="run" />
    <section class="history" aria-labelledby="history-h">
      <h3 id="history-h" class="pn-label">How it got there</h3>
      <div class="cols">
        <div class="main">
          <TurnDetailPanel v-if="detail.turnId" :detail="run.turnDetails[detail.turnId] ?? null" :roster="who" :loading="detail.loading" :error="detail.error" @close="detail.turnId = null" />
          <Timeline :steps="run.steps" :roster="who" :events-by-turn="byTurn" :tokens="run.feed.tokens" @citation="emit('citation', $event)" @open-turn="openTurn" />
        </div>
        <aside class="side"><StanceChart :trajectories="run.trajectories" :roster="who" :max-seq="lastSeq" :phases="phases" /></aside>
      </div>
    </section>
  </div>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
}

.history h3 {
  margin: 0 0 var(--pn-space-2);
  padding-top: var(--pn-space-4);
  border-top: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
}

.cols {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(18rem, 22rem);
  align-items: start;
  gap: var(--pn-space-5);
}

@media (max-width: 1100px) {
  .cols {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
