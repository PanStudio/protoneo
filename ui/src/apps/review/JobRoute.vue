<script setup lang="ts">
// Where this paper is and whose move it is (spec 09, path): the route of views
// on the left, your move on the right. The route's legs are the views; their
// stops are the nine stages. Your move names the one thing the paper waits on
// you for and takes you there; when the panel holds the work it says what the
// panel is doing; when the run stopped it says why.
import { computed } from 'vue'
import type { Move } from '../../kernel/ui/move'
import type { RouteLeg } from '../../kernel/ui/PRoute.vue'
import PRouteMove from '../../kernel/ui/PRouteMove.vue'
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

const move = computed<Move>(() => {
  const next = props.next
  if (next) {
    const id = props.stages[waitingAt.value]?.id ?? next.tab
    const here = next.tab === tab.value
    return { state: 'waiting', step: step.value, title: next.label, why: here ? 'It is on this page.' : (WHY[id] ?? null), go: here ? null : { id: next.tab, label: next.label } }
  }
  if (props.stopped) return { state: 'blocked', step: null, title: 'The run stopped', why: props.stopped, go: tab.value === 'record' ? null : { id: 'record', label: 'Open the record' } }
  if (props.live) {
    const r = running.value
    const title = r ? `${r.label}${r.detail ? ` · ${r.detail}` : ''}` : 'The panel is working'
    return { state: 'working', step: step.value, title, why: 'Read the paper meanwhile; this page fills in as turns land.', go: tab.value === 'panel' ? null : { id: 'panel', label: 'Watch the panel' } }
  }
  return { state: 'done', step: null, title: 'Every step is done', why: null, go: null }
})
</script>

<template>
  <PRouteMove v-model="tab" :legs="legs" :move="move" label="Views of this paper, along its route" :why-lines="1" @go="(id) => (tab = id)" />
</template>
