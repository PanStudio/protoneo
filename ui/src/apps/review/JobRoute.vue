<script setup lang="ts">
// Where this paper is and whose move it is (spec 09, path): the route of views
// on the left, your move on the right. The route's legs are the views; their
// stops are the nine stages. Your move names the one thing the paper waits on
// you for and takes you there; when the panel holds the work it says what the
// panel is doing; when the run stopped it says why.
import { computed } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision, { type DecisionState } from '../../kernel/ui/PDecision.vue'
import PRoute, { type RouteLeg } from '../../kernel/ui/PRoute.vue'
import type { Stage } from '../../kernel/ui/PStageRail.vue'
import type { NextAction } from './desk/stages'

const props = defineProps<{
  stages: readonly Stage[]
  next: NextAction | null
  /** 'review' for a reviewer's form, 'report' for everyone else. */
  docTab: string
  live: boolean
  stopped: string | null
  events: number
}>()
const tab = defineModel<string>({ required: true })

const LEGS: [string, string[]][] = [
  ['paper', ['intake', 'read', 'analysis']],
  ['panel', ['panel', 'debate', 'synthesis']],
  ['agenda', ['agenda']],
  ['doc', ['review', 'export']],
]
const LABEL: Record<string, string> = { paper: 'Paper', panel: 'Panel', agenda: 'Agenda' }

const legs = computed<RouteLeg[]>(() => [
  ...LEGS.map(([id, ids]) => ({
    id: id === 'doc' ? props.docTab : id,
    label: id === 'doc' ? (props.docTab === 'review' ? 'Your review' : 'Report') : LABEL[id]!,
    stages: props.stages.filter((s) => ids.includes(s.id)),
  })),
  { id: 'record', label: 'Record', stages: [], detail: props.events ? `${props.events} ${props.events === 1 ? 'event' : 'events'}` : 'The log' },
])

const STEP_TAB: Record<string, string> = { agenda: 'agenda', review: 'review', export: 'review' }
const WHY: Record<string, string> = {
  agenda: 'The panel stopped at its agenda. You pick what it debates next.',
  review: 'The panel drafted every answer. An answer is yours once you confirm or edit it.',
  export: 'Every answer is yours. Write the form file you hand in.',
}

const waitingAt = computed(() => props.stages.findIndex((s) => s.state === 'waiting' && STEP_TAB[s.id]))
const running = computed(() => props.stages.find((s) => s.state === 'running') ?? null)
const step = computed(() => {
  const at = waitingAt.value >= 0 ? waitingAt.value : props.stages.findIndex((s) => s === running.value)
  return at >= 0 ? `Step ${at + 1} of ${props.stages.length}` : null
})

const move = computed<{ state: DecisionState; title: string; why: string | null; go: { tab: string; label: string } | null }>(() => {
  const next = props.next
  if (next) {
    const id = props.stages[waitingAt.value]?.id ?? next.tab
    const here = next.tab === tab.value
    return { state: 'waiting', title: next.label, why: here ? 'It is on this page.' : (WHY[id] ?? null), go: here ? null : { tab: next.tab, label: next.label } }
  }
  if (props.stopped) return { state: 'blocked', title: 'The run stopped', why: props.stopped, go: tab.value === 'record' ? null : { tab: 'record', label: 'Open the record' } }
  if (props.live) {
    const r = running.value
    const title = r ? `${r.label}${r.detail ? ` · ${r.detail}` : ''}` : 'The panel is working'
    return { state: 'working', title, why: 'Read the paper meanwhile; this page fills in as turns land.', go: tab.value === 'panel' ? null : { tab: 'panel', label: 'Watch the panel' } }
  }
  return { state: 'done', title: 'Every step is done', why: null, go: null }
})
</script>

<template>
  <div :class="['job-route', `move-${move.state}`, { 'has-go': move.go }]">
    <PRoute v-model="tab" :legs="legs" label="Views of this paper, along its route" class="legs" />
    <PDecision class="move" compact :state="move.state" :title="move.title" :step="move.state === 'waiting' || move.state === 'working' ? step : null">
      <template v-if="move.why">{{ move.why }}</template>
      <template v-if="move.go" #primary>
        <PButton :variant="move.state === 'waiting' ? 'primary' : 'secondary'" size="sm" icon-right="right" @click="tab = move.go.tab">{{ move.go.label }}</PButton>
      </template>
    </PDecision>
  </div>
</template>

<style scoped>
.job-route {
  container: job-route / inline-size;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(300px, 440px);
  align-items: center;
  gap: var(--pn-space-5);
}

.move {
  margin-block: 6px;
  padding-block: 10px;
}

.move :deep(.say) {
  flex-basis: 180px;
}

.move :deep(.why) {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 1;
  line-clamp: 1;
  overflow: hidden;
}

.move-done .move {
  background: none;
  box-shadow: none;
}

.move-done .move::before {
  display: none;
}

@media (max-width: 1100px) {
  .job-route {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
  }

  .move {
    margin-block: 0 10px;
  }

  .move-done .move {
    display: none;
  }
}

/* A phone keeps one line for the move: whose turn, then the button that names it. */
@media (max-width: 700px) {
  .move :deep(.why) {
    display: none;
  }

  .move {
    flex-wrap: nowrap;
    padding-block: 8px;
  }

  .has-go .move :deep(.title) {
    display: none;
  }

  .has-go .move :deep(.say) {
    flex: 1 1 auto;
    white-space: nowrap;
  }

  .has-go .move :deep(.step) {
    display: none;
  }
}
</style>
