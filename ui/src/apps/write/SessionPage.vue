<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import NoteEditor from '../../kernel/reading/NoteEditor.vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PSplit from '../../kernel/ui/PSplit.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PTabs from '../../kernel/ui/PTabs.vue'
import { formatWhen } from '../../kernel/ui/status'
import DiffViewer from './DiffViewer.vue'
import HandoffPanel from './HandoffPanel.vue'
import TurnActivity from './TurnActivity.vue'
import VerificationPanel from './VerificationPanel.vue'
import { useWriteStore, type WriteTurn } from './store'

const props = defineProps<{ sessionId: string }>()
const route = useRoute()
const router = useRouter()
const write = useWriteStore()
const task = ref('')
const failure = ref<string | null>(null)

const selectedId = computed(() => typeof route.query.turn === 'string' ? route.query.turn : '')
const current = computed(() =>
  write.turn?.turn_id === selectedId.value && write.turn.session_id === props.sessionId ? write.turn : null)
const settled = computed(() => !!current.value && ['completed', 'failed', 'cancelled'].includes(current.value.status))
const tab = computed({
  get: () => typeof route.query.tab === 'string' ? route.query.tab : 'task',
  set: (value: string) => void router.replace({ query: { ...route.query, tab: value } }),
})
const tabs = computed(() => [
  { id: 'task', label: 'Task' },
  { id: 'activity', label: 'Activity', disabled: !current.value },
  { id: 'changes', label: 'Changes', disabled: !current.value },
  { id: 'verification', label: 'Verification', disabled: !current.value },
])

async function openTurn(id: string): Promise<void> {
  await router.replace({ query: { ...route.query, turn: id, tab: 'activity' } })
}

async function launchTask(): Promise<void> {
  failure.value = null
  try {
    const made = await write.launchTask(props.sessionId, task.value.trim())
    task.value = ''
    await openTurn(made.turn_id)
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

function launched(turn: WriteTurn): void {
  void openTurn(turn.turn_id)
}

async function cancel(): Promise<void> {
  if (!current.value) return
  failure.value = null
  try {
    await write.cancel(current.value.turn_id)
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

watch(() => props.sessionId, () => void write.loadSession(props.sessionId), { immediate: true })
watch(selectedId, async (id) => {
  write.stopFollowing()
  if (!id) return
  try {
    const loaded = await write.loadTurn(id)
    if (loaded.session_id !== props.sessionId) throw new Error('This turn belongs to another session')
    await Promise.all([write.loadEvents(id), write.loadDiff(id)])
    if (loaded.status === 'pending' || loaded.status === 'running') void write.follow(id)
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}, { immediate: true })
onBeforeUnmount(() => write.stopFollowing())
</script>

<template>
  <PPage :title="write.session?.session_id === sessionId ? write.session.active_file : 'Write session'" :crumbs="[{ label: 'Write', to: '/write' }]" flush>
    <template v-if="write.session?.session_id === sessionId" #meta>
      <span class="path">{{ write.session.workspace_path }}</span>
      <POwn :by="write.session.origin_review_run_id ? 'panel' : 'you'" inline>
        {{ write.session.origin_review_run_id ? 'From review' : 'Your task' }}
      </POwn>
      <PStatus
        v-if="current"
        :status="current.status"
        :label="current.status === 'failed' ? `Stopped: ${current.error || 'turn failed'}` : undefined"
      />
    </template>
    <template #actions>
      <PButton icon="plus" :to="{ name: 'write-new' }">Start a session</PButton>
      <PButton v-if="current && !settled" variant="danger" icon="stop" :loading="write.busy" @click="cancel">Cancel turn</PButton>
    </template>
    <template #tabs><PTabs v-model="tab" label="Write views" :tabs="tabs" /></template>

    <PEmpty v-if="write.error && !write.session" title="Could not open this session" tone="bad" class="pad">
      {{ write.error }}
      <template #actions><PButton size="sm" variant="primary" @click="write.loadSession(sessionId)">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="write.session?.session_id !== sessionId" :lines="8" class="pad" />
    <PSplit v-else :initial="300" :min="250" :max="440" storage-key="write-history" class="split">
      <template #left><div class="main">
        <PEmpty v-if="failure" title="Action failed" tone="bad" class="err-box">{{ failure }}</PEmpty>
        <PEmpty v-else-if="write.error && tab !== 'task'" title="Could not load turn data" tone="bad" class="err-box">{{ write.error }}</PEmpty>
        <template v-if="tab === 'task'">
          <HandoffPanel v-if="write.session.origin_review_run_id" :session-id="sessionId" :run-id="write.session.origin_review_run_id" @launched="launched" />
          <section v-else class="composer">
            <div class="pn-section-head">
              <div>
                <h2>Task</h2>
                <p>Describe the manuscript change. The writer uses local file tools in this workspace.</p>
              </div>
            </div>
            <NoteEditor
              v-model="task"
              verb="Start turn"
              icon="play"
              label="Instructions"
              placeholder="Describe the change, the relevant section, and any facts that must stay unchanged."
              :rows="8"
              :max="16000"
              :busy="write.busy"
              :cancel="false"
              @submit="launchTask"
              @cancel="task = ''"
            >
              <template #extra><span class="count pn-num">{{ task.length.toLocaleString() }} / 16,000</span></template>
            </NoteEditor>
          </section>
        </template>
        <TurnActivity v-else-if="tab === 'activity' && current" :turn="current" :events="write.events" :following="write.following" />
        <DiffViewer v-else-if="tab === 'changes' && current" :view="write.diff" :settled="settled" />
        <VerificationPanel v-else-if="tab === 'verification' && current" :session="write.session" :turn="current" />
        <PEmpty v-else title="Choose a turn">Select a turn from the history to inspect its activity and file changes.</PEmpty>
      </div></template>
      <template #right>
        <aside class="history">
          <div class="history-head"><h2 class="pn-label">Turns</h2><span class="pn-num">{{ write.turns.length }}</span></div>
          <PEmpty v-if="!write.turns.length" title="No turns yet" class="hist-empty">Start a task on the left to record the first turn.</PEmpty>
          <ol v-else>
            <li v-for="(item, index) in write.turns" :key="item.turn_id">
              <button type="button" :class="['turn-row', { chosen: selectedId === item.turn_id }]" :aria-current="selectedId === item.turn_id || undefined" @click="openTurn(item.turn_id)">
                <span class="ordinal pn-num">{{ write.turns.length - index }}</span>
                <span class="turn-body">
                  <strong>{{ item.task_prompt.split('\n')[0] }}</strong>
                  <span class="turn-meta"><PStatus :status="item.status" :label="item.status === 'failed' ? 'Stopped' : undefined" /><small>{{ formatWhen(item.created_at) }}</small></span>
                </span>
              </button>
            </li>
          </ol>
          <div v-if="write.session.origin_review_run_id" class="origin">
            <span class="pn-label">Origin review run</span>
            <RouterLink :to="{ name: 'run', params: { runId: write.session.origin_review_run_id } }" class="pn-mono">{{ write.session.origin_review_run_id }}</RouterLink>
          </div>
        </aside>
      </template>
    </PSplit>
  </PPage>
</template>

<style scoped>
.pad {
  margin: 24px 32px;
}

.split {
  min-height: 560px;
}

.main {
  padding: var(--pn-space-5) var(--pn-page-pad) 56px;
  max-width: 1000px;
}

.path {
  font-family: var(--pn-font-mono);
  overflow-wrap: anywhere;
}

.err-box {
  margin-bottom: var(--pn-space-4);
}

.composer {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.composer :deep(.field) {
  min-height: 200px;
}

.count {
  margin-right: var(--pn-space-2);
  color: var(--pn-text-faint);
  font-size: 12px;
}

/* The turns of this session, newest first; the one in view is lifted like the current place in the nav. */
.history {
  height: 100%;
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-3) var(--pn-space-2);
  border-left: 1px solid var(--pn-border);
}

.history-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  padding: 2px var(--pn-space-3) var(--pn-space-2);
}

.history-head span,
.ordinal {
  color: var(--pn-text-faint);
  font-size: 12px;
}

.history ol {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.turn-row {
  width: 100%;
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr);
  align-items: baseline;
  gap: 8px;
  padding: 10px var(--pn-space-3);
  border: 0;
  border-radius: var(--pn-radius-md);
  background: transparent;
  color: var(--pn-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.turn-row:hover {
  background: var(--pn-surface-muted);
}

.turn-row.chosen {
  background: var(--pn-surface);
  box-shadow: var(--pn-shadow-sheet);
}

.turn-body {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.turn-body strong {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  overflow: hidden;
  font-size: var(--pn-text-sm);
  font-weight: 500;
  line-height: 1.35;
}

.turn-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px 10px;
  font-size: var(--pn-text-xs);
}

.turn-meta small {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.hist-empty {
  padding-inline: var(--pn-space-3);
}

.origin {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: var(--pn-space-4);
  padding: var(--pn-space-3) var(--pn-space-3) 0;
  border-top: 1px solid var(--pn-border);
  font-size: 12px;
  overflow-wrap: anywhere;
}

@media (max-width: 960px) {
  .main {
    padding: 20px 16px 32px;
  }

  .history {
    border-left: 0;
    border-top: 1px solid var(--pn-border);
  }
}
</style>
