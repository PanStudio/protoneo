<script setup lang="ts">
import { computed } from 'vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PProgress from '../../kernel/ui/PProgress.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatWhen, statusTone } from '../../kernel/ui/status'
import type { WriteEvent, WriteTurn } from './store'

const props = defineProps<{ turn: WriteTurn; events: WriteEvent[]; following: boolean }>()
const shown = computed(() => props.events.slice(-250))
const hidden = computed(() => Math.max(0, props.events.length - shown.value.length))
// Only the newest status event of a turn still in that state may draw the live lamp; older ones are history.
const liveStatusId = computed(() => {
  const last = [...props.events].reverse().find((e) => e.body.type === 'write_status')
  return last && String(last.body.status) === props.turn.status ? last.event_id : null
})

function logStatus(event: WriteEvent): string {
  const status = String(event.body.status ?? 'pending')
  return statusTone(status) === 'live' && event.event_id !== liveStatusId.value ? 'settled' : status
}

function label(event: WriteEvent): string {
  const body = event.body
  const type = typeof body.type === 'string' ? body.type : 'event'
  if (type === 'write_status') return logStatus(event) === 'settled' ? 'Turn started' : `Turn ${String(body.status ?? 'updated')}`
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
    <div class="pn-section-head">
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
          <div class="index pn-num">{{ event.event_id }}</div>
          <div class="content">
            <div class="event-head">
              <PStatus v-if="event.body.type === 'write_status'" :status="logStatus(event)" :label="label(event)" />
              <strong v-else>{{ label(event) }}</strong>
              <span>{{ formatWhen(event.created_at) }}</span>
            </div>
            <p v-if="detail(event)">{{ detail(event) }}</p>
          </div>
        </li>
      </ol>
    </POwn>
  </section>
</template>

<style scoped>
.activity {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.notice {
  padding: 10px 14px;
  border-radius: var(--pn-radius);
  background: var(--pn-surface-muted);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.trimmed {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

/* What the writer did, in order: a number, the act, when; its words under it. */
.timeline {
  list-style: none;
  margin: 0;
  padding: 0;
}

.timeline li {
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr);
  gap: var(--pn-space-2);
  padding: 9px 0;
  border-bottom: 1px solid var(--pn-border);
}

.timeline li:last-child {
  border-bottom: 0;
}

.index {
  padding-top: 2px;
  color: var(--pn-text-faint);
  font-size: 12px;
  text-align: right;
}

.content {
  min-width: 0;
}

.event-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.event-head strong {
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.event-head span:last-child {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.content p {
  margin: 4px 0 0;
  max-width: 76ch;
  max-height: 140px;
  overflow: auto;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
