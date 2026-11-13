<script setup lang="ts">
import { computed } from 'vue'
import PBadge from '../../kernel/ui/PBadge.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PProgress from '../../kernel/ui/PProgress.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatWhen } from '../../kernel/ui/status'
import type { WriteEvent, WriteTurn } from './store'

const props = defineProps<{ turn: WriteTurn; events: WriteEvent[]; following: boolean }>()
const shown = computed(() => props.events.slice(-250))
const hidden = computed(() => Math.max(0, props.events.length - shown.value.length))

function label(event: WriteEvent): string {
  const body = event.body
  const type = typeof body.type === 'string' ? body.type : 'event'
  if (type === 'write_status') return `Turn ${String(body.status ?? 'updated')}`
  if (type === 'tool_execution_start') return `Started ${String(body.toolName ?? 'tool')}`
  if (type === 'tool_execution_end') return `Finished ${String(body.toolName ?? 'tool')}`
  if (type === 'session') return 'Agent session opened'
  if (type === 'receipt') return 'Agent receipt'
  const raw = type.replaceAll('_', ' ')
  return raw.charAt(0).toUpperCase() + raw.slice(1)
}

function detail(event: WriteEvent): string {
  const body = event.body
  if (typeof body.error === 'string') return body.error
  if (typeof body.text === 'string') return body.text
  if (typeof body.message === 'string') return body.message
  if (typeof body.outcome === 'string') return `Outcome: ${body.outcome}`
  return ''
}
</script>

<template>
  <section class="activity">
    <div class="head pn-section-rule">
      <div>
        <h2>Activity</h2>
        <p>Events are saved as the turn runs. Reopen this page to replay them.</p>
      </div>
      <PStatus :status="turn.status" :label="turn.status === 'failed' ? 'Stopped' : undefined" />
    </div>
    <PEmpty v-if="turn.status === 'failed'" title="Stopped" tone="bad">
      {{ turn.error || 'The writer did not finish this turn. Earlier edits remain in the workspace.' }}
    </PEmpty>
    <p v-else-if="turn.status === 'cancelled'" class="notice">Stopped: cancelled by you. Edits already written remain in the workspace.</p>
    <p v-else-if="turn.status === 'completed' && !turn.changed_files.length" class="notice">Finished without changing a tracked manuscript file.</p>
    <PProgress v-else-if="following && turn.status === 'running'" label="Running workspace edits" current="Streaming activity events" />
    <PEmpty v-if="!events.length" title="No events yet">
      {{ turn.status === 'pending' || turn.status === 'running' ? 'Waiting for the writer to report progress.' : 'This turn has no recorded events.' }}
    </PEmpty>
    <POwn v-else by="panel" label="Writer activity">
      <p v-if="hidden" class="trimmed pn-num">Showing the latest 250 of {{ events.length }} events.</p>
      <ol class="timeline">
        <li v-for="event in shown" :key="event.event_id" :class="{ status: event.body.type === 'write_status' }">
          <div class="index pn-num">{{ String(event.event_id).padStart(3, '0') }}</div>
          <div class="content">
            <div class="event-head">
              <strong>{{ label(event) }}</strong>
              <span>{{ formatWhen(event.created_at) }}</span>
            </div>
            <p v-if="detail(event)">{{ detail(event) }}</p>
            <PBadge
              v-if="event.body.type === 'write_status'"
              :tone="event.body.status === 'completed' ? 'ok' : event.body.status === 'failed' ? 'bad' : 'neutral'"
            >
              {{ event.body.status }}
            </PBadge>
          </div>
        </li>
      </ol>
    </POwn>
  </section>
</template>

<style scoped>
.activity { display: flex; flex-direction: column; gap: 16px; }
.head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; border-bottom: 1px solid var(--pn-border-strong); padding-bottom: 8px; }
.head h2 { font-size: var(--pn-text-lg); }
.head p { color: var(--pn-text-faint); font-size: var(--pn-text-sm); margin-top: 3px; }
.notice { padding: 10px 12px; border-left: 3px solid var(--pn-border-strong); background: var(--pn-surface-muted); color: var(--pn-text-muted); }
.notice.bad { border-color: var(--pn-danger); background: var(--pn-danger-soft); color: var(--pn-danger); }
.notice.live { border-color: var(--pn-accent); background: var(--pn-accent-soft); color: var(--pn-accent); }
.trimmed { color: var(--pn-text-faint); font-size: var(--pn-text-sm); }
.timeline { list-style: none; margin: 0; padding: 0; border-top: 1px solid var(--pn-border); }
.timeline li { display: grid; grid-template-columns: 54px minmax(0, 1fr); border-bottom: 1px solid var(--pn-border); }
.timeline li.status { background: var(--pn-surface-muted); }
.index { padding: 10px 8px; color: var(--pn-text-faint); border-right: 1px solid var(--pn-border); font: var(--pn-text-xs) var(--pn-font-mono); text-align: center; }
.content { padding: 9px 12px; min-width: 0; }
.event-head { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.event-head strong { font-size: var(--pn-text-sm); font-weight: 600; }
.event-head span { font-size: var(--pn-text-xs); color: var(--pn-text-faint); }
.content p { margin: 4px 0 0; color: var(--pn-text-muted); font-size: var(--pn-text-sm); white-space: pre-wrap; overflow-wrap: anywhere; max-height: 140px; overflow: auto; }
.content :deep(.pn-badge) { margin-top: 6px; }
</style>
