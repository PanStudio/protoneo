<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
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
  <PPage :title="write.session?.session_id === sessionId ? write.session.active_file : 'Write session'" :crumbs="[{ label: 'Write', to: '/write' }]" wide flush>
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
          <POwn v-else by="you" label="Yours · task" class="composer-own">
            <section class="composer">
              <div class="section-head pn-section-rule">
                <h2>Task</h2>
                <p>Describe the manuscript change. The writer uses local file tools in this workspace.</p>
              </div>
              <label for="write-task">Instructions</label>
              <textarea
                id="write-task"
                v-model="task"
                class="pn-input pn-prose"
                rows="10"
                maxlength="16000"
                placeholder="Describe the change, the relevant section, and any facts that must stay unchanged."
              />
              <div class="composer-foot">
                <span class="pn-num">{{ task.length }} / 16,000 characters</span>
                <PButton variant="primary" icon="play" :disabled="!task.trim()" :loading="write.busy" @click="launchTask">Start turn</PButton>
              </div>
            </section>
          </POwn>
        </template>
        <TurnActivity v-else-if="tab === 'activity' && current" :turn="current" :events="write.events" :following="write.following" />
        <DiffViewer v-else-if="tab === 'changes' && current" :view="write.diff" :settled="settled" />
        <VerificationPanel v-else-if="tab === 'verification' && current" :session="write.session" :turn="current" />
        <PEmpty v-else title="Choose a turn">Select a turn from the history to inspect its activity and file changes.</PEmpty>
      </div></template>
      <template #right><aside class="history"><div class="history-head"><h2>Turn history</h2><span class="pn-num">{{ write.turns.length }}</span></div><PEmpty v-if="!write.turns.length" title="No turns yet" class="hist-empty">Start a task on the left to record the first turn.</PEmpty><ol v-else><li v-for="(item, index) in write.turns" :key="item.turn_id"><button type="button" :class="['turn-row', { chosen: selectedId === item.turn_id }]" @click="openTurn(item.turn_id)"><span class="ordinal">{{ String(write.turns.length - index).padStart(2, '0') }}</span><span class="turn-body"><strong>{{ item.task_prompt.split('\n')[0] }}</strong><small>{{ formatWhen(item.created_at) }}</small></span><PStatus :status="item.status" :label="item.status === 'failed' ? 'Stopped' : undefined" /></button></li></ol><div v-if="write.session.origin_review_run_id" class="origin"><small>Origin Review run</small><RouterLink :to="{ name: 'run', params: { runId: write.session.origin_review_run_id } }" class="pn-mono">{{ write.session.origin_review_run_id }}</RouterLink></div></aside></template>
    </PSplit>
  </PPage>
</template>

<style scoped>
.pad { margin: 24px 32px; }
.split { min-height: 560px; }
.main { padding: 32px 40px 56px; max-width: 1040px; }
.path { font-family: var(--pn-font-mono); overflow-wrap: anywhere; }
.err-box { margin-bottom: var(--pn-space-4); }
.hist-empty { padding-inline: var(--pn-space-4); }
.composer { display: flex; flex-direction: column; gap: 20px; }
.section-head { border-bottom: 1px solid var(--pn-border-strong); padding-bottom: 10px; margin-bottom: 6px; }
.section-head h2 { font-size: var(--pn-text-lg); }
.section-head p { color: var(--pn-text-muted); margin-top: 4px; }
.composer label { font-weight: 500; font-size: var(--pn-text-sm); }
.composer textarea { width: 100%; min-height: 230px; resize: vertical; line-height: 1.55; }
.composer-foot { display: flex; align-items: center; justify-content: space-between; gap: 12px; color: var(--pn-text-faint); font-size: var(--pn-text-sm); }
.history { height: 100%; border-left: 1px solid var(--pn-border); background: var(--pn-surface); }
.history-head { display: flex; justify-content: space-between; align-items: center; padding: 14px 16px; border-bottom: 1px solid var(--pn-border-strong); }
.history-head h2 { font-size: var(--pn-text-md); }
.history-head span, .ordinal { font: var(--pn-text-sm) var(--pn-font-mono); color: var(--pn-text-faint); }
.history ol { margin: 0; padding: 0; list-style: none; }
.turn-row { width: 100%; display: grid; grid-template-columns: 32px minmax(0, 1fr); align-items: start; gap: 6px 10px; padding: 18px 20px; text-align: left; background: transparent; border: 0; border-bottom: 1px solid var(--pn-border); color: var(--pn-text); cursor: pointer; font: inherit; }
.turn-row:hover, .turn-row.chosen { background: var(--pn-surface-muted); }
.turn-row.chosen { box-shadow: inset var(--pn-rule-own) 0 var(--pn-own-you); }
.turn-body { display: flex; flex: 1; min-width: 0; flex-direction: column; gap: 5px; }
.turn-body strong { font-size: var(--pn-text-sm); font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.turn-body small { color: var(--pn-text-faint); font-size: var(--pn-text-xs); }
.turn-row :deep(.pn-status) { grid-column: 2; justify-self: start; }
.origin { display: flex; flex-direction: column; gap: 4px; padding: 16px; border-top: 1px solid var(--pn-border); overflow-wrap: anywhere; }
.origin small { color: var(--pn-text-faint); font: var(--pn-text-xs) var(--pn-font-mono); }
@media (max-width: 960px) { .main { padding: 20px 16px 32px; } .history { border-left: 0; border-top: 1px solid var(--pn-border); } }
</style>
