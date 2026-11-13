<script setup lang="ts">
// One writing session: a manuscript in a workspace, your instructions, and the
// writer's edits. The writer edits the file in place and every edit waits for
// you: keep it or set it aside. One decision leads the page and says whose
// move it is; the edits follow, oldest first, each in pencil with what it
// changed; your instruction box sits at the foot.
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { clockTime } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision, { type DecisionState } from '../../kernel/ui/PDecision.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PExchange, { type ExchangeState } from '../../kernel/ui/PExchange.vue'
import PPage from '../../kernel/ui/PPage.vue'
import type { Where } from '../../kernel/ui/PProvenance.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PSteer from '../../kernel/ui/PSteer.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { formatWhen } from '../../kernel/ui/status'
import DiffViewer from './DiffViewer.vue'
import HandoffPanel from './HandoffPanel.vue'
import { chronological, isLive, plural, proposesEdit, sessionProgress, writerPhase } from './progress'
import { useWriteStore, type WriteEvent, type WriteTurn } from './store'
import TurnActivity from './TurnActivity.vue'
import { setVerdict, verdictOf } from './verdicts'
import VerificationPanel from './VerificationPanel.vue'

const props = defineProps<{ sessionId: string }>()
const route = useRoute()
const write = useWriteStore()
const task = ref('')
const failure = ref<string | null>(null)
const steer = ref<InstanceType<typeof PSteer> | null>(null)
const handoff = ref<HTMLElement | null>(null)
/** Turns whose steps you opened, with their saved events. */
const logs = shallowRef<Record<string, WriteEvent[] | null>>({})
/** Turns you asked to have checked again by a review. */
const checking = ref<string[]>([])

const session = computed(() => (write.session?.session_id === props.sessionId ? write.session : null))
const turns = computed(() => chronological(write.turns.filter((t) => t.session_id === props.sessionId)))
const progress = computed(() => sessionProgress(turns.value))
const drafting = computed(() => progress.value.drafting)
const reviewed = computed(() => progress.value.edits.length - progress.value.waiting.length)
const fromReview = computed(() => session.value?.origin_review_run_id ?? null)
const followed = computed(() => (drafting.value && write.events[0]?.turn_id === drafting.value.turn_id ? write.events : []))
const phase = computed(() => writerPhase(followed.value.at(-1)?.body) ?? (drafting.value?.status === 'pending' ? 'Waiting for a model' : null))

interface Move {
  state: DecisionState
  eyebrow?: string
  title: string
  why: string
  go: { label: string; icon: string; act: () => void } | null
}

const move = computed<Move>(() => {
  const p = progress.value
  const file = session.value?.active_file ?? 'the manuscript'
  if (p.waiting.length) {
    const n = p.waiting.length
    return {
      state: 'waiting',
      title: `Review ${plural(n, 'proposed edit')}`,
      why: `The writer changed ${file} in place. Keep each edit or set it aside; until you do, it stays unreviewed.${p.drafting ? ' The writer is drafting another meanwhile.' : ''}`,
      go: { label: n === 1 ? 'Review the edit' : 'Review the first edit', icon: 'down', act: () => reveal(p.waiting[0]!.turn_id) },
    }
  }
  if (p.drafting) {
    return { state: 'working', eyebrow: 'The writer has it', title: 'The writer is drafting', why: '', go: null }
  }
  if (p.stopped) {
    const t = p.stopped
    return {
      state: 'blocked',
      eyebrow: t.status === 'cancelled' ? 'Stopped by you' : 'The writer stopped',
      title: 'Ask again, or change the instructions',
      why: t.status === 'cancelled' ? 'You stopped the last turn before it changed the manuscript.' : `${t.error || 'The last turn ended without an edit.'} Nothing in ${file} changed.`,
      go: { label: 'Ask again', icon: 'chat', act: () => ask(t.task_prompt) },
    }
  }
  if (!p.total && fromReview.value && write.weaknesses.length) {
    return {
      state: 'waiting',
      title: 'Choose the findings the writer addresses',
      why: `The review left ${plural(write.weaknesses.length, 'standing finding')} on ${file}. Pick the ones to hand over; every edit the writer makes waits for you.`,
      go: { label: 'Choose findings', icon: 'down', act: revealHandoff },
    }
  }
  if (!p.total) {
    return {
      state: 'waiting',
      title: 'Ask for an edit',
      why: `Tell the writer what to change in ${file}. Its edits wait for you; nothing is kept until you keep it.`,
      go: { label: 'Instruct the writer', icon: 'edit', act: () => steer.value?.focus() },
    }
  }
  const kept = p.edits.filter((t) => verdictOf(t.turn_id)?.verdict === 'kept').length
  const aside = p.edits.length - kept
  return {
    state: 'done',
    title: p.edits.length ? `Every edit is reviewed: ${kept} kept, ${aside} set aside` : 'The writer made no edit to review',
    why: 'Ask for another edit below when you want one.',
    go: null,
  }
})

function smooth(): ScrollBehavior {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
}

function reveal(turnId: string): void {
  const el = document.getElementById(`turn-${turnId}`)
  el?.scrollIntoView({ block: 'start', behavior: smooth() })
  el?.querySelector<HTMLElement>('[data-first-act] button, [data-first-act]')?.focus({ preventScroll: true })
}

function revealHandoff(): void {
  handoff.value?.scrollIntoView({ block: 'start', behavior: smooth() })
  handoff.value?.querySelector<HTMLInputElement>('input[type="checkbox"]')?.focus({ preventScroll: true })
}

function ask(prefill: string): void {
  task.value = prefill
  void nextTick(() => {
    steer.value?.$el?.scrollIntoView?.({ block: 'center', behavior: smooth() })
    steer.value?.focus()
  })
}

async function send(): Promise<void> {
  const text = task.value.trim()
  if (!text) return
  failure.value = null
  try {
    const made = await write.launchTask(props.sessionId, text)
    task.value = ''
    void write.follow(made.turn_id)
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

function launched(turn: WriteTurn): void {
  void write.follow(turn.turn_id)
}

async function stop(): Promise<void> {
  if (!drafting.value) return
  failure.value = null
  try {
    await write.cancel(drafting.value.turn_id)
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

async function toggleSteps(turn: WriteTurn): Promise<void> {
  const id = turn.turn_id
  if (id in logs.value) {
    const rest = { ...logs.value }
    delete rest[id]
    logs.value = rest
    return
  }
  logs.value = { ...logs.value, [id]: null }
  try {
    const events = isLive(turn) ? write.events : await write.turnEvents(id)
    if (id in logs.value) logs.value = { ...logs.value, [id]: events }
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

function eventsOf(turn: WriteTurn): WriteEvent[] {
  return isLive(turn) && followed.value.length ? followed.value : (logs.value[turn.turn_id] ?? [])
}

/** The exchange's state: drawn in pencil until you keep it or set it aside. */
function stateOf(turn: WriteTurn): ExchangeState {
  if (isLive(turn)) return 'streaming'
  const v = verdictOf(turn.turn_id)?.verdict
  if (v === 'kept') return 'accepted'
  if (v === 'set_aside') return 'rejected'
  if ((turn.status === 'failed' || turn.status === 'cancelled') && !proposesEdit(turn)) return 'error'
  return 'idle'
}

function stoppedWords(turn: WriteTurn): string {
  if (turn.status === 'cancelled') return 'You stopped this turn before it changed anything.'
  return `The writer stopped without an edit. ${turn.error || 'It gave no reason.'}`
}

const WHERE = new Set<string>(['local', 'network', 'cloud'])
function where(turn: WriteTurn): Where | null {
  return WHERE.has(turn.model_locality) ? (turn.model_locality as Where) : null
}

function cost(turn: WriteTurn): string | null {
  if (isLive(turn)) return null
  let added = 0
  let removed = 0
  for (const line of turn.diff_text.split('\n')) {
    if (line.startsWith('+++') || line.startsWith('---')) continue
    if (line.startsWith('+')) added++
    else if (line.startsWith('-')) removed++
  }
  if (added || removed) return `+${added} −${removed} lines`
  return turn.changed_files.length ? plural(turn.changed_files.length, 'file') : null
}

function canCheck(turn: WriteTurn): boolean {
  const file = session.value?.active_file ?? ''
  const changed = turn.changed_files.includes(file) || (file.endsWith('.tex') && turn.changed_files.some((path) => path.endsWith('.tex')))
  return turn.status === 'completed' && changed && !write.verifications.some((v) => v.turn_id === turn.turn_id)
}

function undoAsk(turn: WriteTurn): string {
  const when = clockTime(turn.completed_at ?? turn.created_at)
  return `Undo the edit you made${when ? ` at ${when}` : ''} to ${turn.changed_files.join(', ')}: put those lines back exactly as they were.`
}

function check(turnId: string): void {
  checking.value = checking.value.includes(turnId) ? checking.value.filter((id) => id !== turnId) : [...checking.value, turnId]
}

const showsCheck = (turn: WriteTurn) => checking.value.includes(turn.turn_id) || write.verifications.some((v) => v.turn_id === turn.turn_id)

// Review jobs give the scores of the checks; poll them while a check is still reading.
let jobsTimer: ReturnType<typeof setTimeout> | null = null
const checksPending = computed(() =>
  write.verifications.some((v) => {
    if (v.session_id !== props.sessionId) return false
    const job = write.reviewJobs.find((j) => j.run_id === v.review_run_id)
    return !job || (!job.decisions.length && job.run_status !== 'failed' && job.run_status !== 'cancelled')
  }),
)
async function refreshJobs(): Promise<void> {
  if (jobsTimer) clearTimeout(jobsTimer)
  jobsTimer = null
  try {
    await write.loadReviewJobs()
  } catch {
    // The scores stay as they were; the check's own link still opens it.
  }
  if (checksPending.value) jobsTimer = setTimeout(() => void refreshJobs(), 5000)
}
watch(checksPending, (pending) => {
  if (pending && !jobsTimer) jobsTimer = setTimeout(() => void refreshJobs(), 5000)
})

watch(
  () => props.sessionId,
  async (id) => {
    write.stopFollowing()
    logs.value = {}
    checking.value = []
    await write.loadSession(id)
    if (write.verifications.length) void refreshJobs()
    const asked = typeof route.query.turn === 'string' ? turns.value.find((t) => t.turn_id === route.query.turn) : null
    if (asked) {
      if (!isLive(asked)) void toggleSteps(asked)
      void nextTick(() => reveal(asked.turn_id))
    }
  },
  { immediate: true },
)
watch(
  () => drafting.value?.turn_id,
  (id) => {
    if (id && !write.following) void write.follow(id)
  },
)
onBeforeUnmount(() => {
  write.stopFollowing()
  if (jobsTimer) clearTimeout(jobsTimer)
})
</script>

<template>
  <PPage :title="session?.active_file ?? 'Writing session'" :crumbs="[{ label: 'Sessions', to: '/write' }]">
    <template v-if="session" #meta>
      <span class="path" :title="session.workspace_path">{{ session.workspace_path }}</span>
      <span v-if="fromReview" class="origin">From <RouterLink :to="{ name: 'run', params: { runId: fromReview } }">the review it came from</RouterLink></span>
      <span v-else class="origin">From your instructions</span>
      <span class="pn-num">{{ plural(progress.edits.length, 'edit') }}</span>
    </template>

    <PEmpty v-if="write.error && !session" title="This session did not load" tone="bad">
      {{ write.error }}
      <template #actions><PButton size="sm" :to="{ name: 'write-list' }">Back to sessions</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="!session" :lines="8" />
    <div v-else class="session">
      <PDecision
        :state="move.state" :eyebrow="move.eyebrow" :title="move.title"
        :step="move.state === 'waiting' && progress.edits.length > 1 ? `${reviewed} of ${progress.edits.length} reviewed` : null"
      >
        <PWorking v-if="move.state === 'working' && drafting" label="Drafting the edit you asked for" :phase="phase" :since="drafting.created_at" />
        <template v-else-if="move.why">{{ move.why }}</template>
        <template v-if="move.go" #primary>
          <PButton variant="primary" :icon="move.go.icon" @click="move.go.act">{{ move.go.label }}</PButton>
        </template>
        <template v-if="move.state === 'working'" #secondary>
          <PButton icon="stop" :loading="write.busy" @click="stop">Stop the writer</PButton>
        </template>
      </PDecision>

      <section v-if="fromReview && !progress.total" ref="handoff" class="block" aria-labelledby="handoff-h">
        <header class="pn-section-head">
          <div>
            <h2 id="handoff-h">Findings from the review</h2>
            <p>Tick the ones the writer should address.</p>
          </div>
        </header>
        <HandoffPanel :session-id="sessionId" :run-id="fromReview" @launched="launched" />
      </section>

      <section v-if="turns.length" class="block" aria-labelledby="edits-h">
        <header class="pn-section-head">
          <div>
            <h2 id="edits-h">Edits</h2>
            <p>Oldest first. What you keep or set aside stays here for the record.</p>
          </div>
        </header>
        <ol class="thread">
          <li v-for="turn in turns" :id="`turn-${turn.turn_id}`" :key="turn.turn_id" class="turn">
            <div class="asked">
              <p class="asked-head">
                <span class="pn-sign pn-sign--ink" aria-hidden="true" />
                <b>{{ turn.weakness_ids.length ? `You handed over ${plural(turn.weakness_ids.length, 'finding')}` : 'You asked' }}</b>
                <span class="pn-faint">{{ formatWhen(turn.created_at) }}</span>
              </p>
              <p :class="['prompt', { long: turn.task_prompt.length > 320 }]">{{ turn.task_prompt }}</p>
            </div>

            <PExchange
              kind="Edit" who="The writer" :model="turn.agent_model_id || null" :where="where(turn)" :cost="cost(turn)"
              :when="isLive(turn) ? null : formatWhen(turn.completed_at ?? turn.created_at)"
              :state="stateOf(turn)" :error="stateOf(turn) === 'error' ? stoppedWords(turn) : null" :lines="0"
            >
              <template #aside>
                <button type="button" class="steps" :aria-expanded="turn.turn_id in logs" @click="toggleSteps(turn)">
                  {{ turn.turn_id in logs ? 'Hide the steps' : 'Show the steps' }}
                </button>
              </template>

              <PWorking v-if="isLive(turn)" inline :label="turn.status === 'pending' ? 'Waiting to start' : `Working in ${session.active_file}`" :phase="phase" :since="turn.created_at" />
              <template v-else-if="proposesEdit(turn)">
                <p v-if="turn.status !== 'completed'" class="partial">
                  {{ turn.status === 'cancelled' ? 'You stopped this turn; these changes were already written.' : `The writer stopped partway (${turn.error || 'no reason given'}); these changes were already written.` }}
                </p>
                <DiffViewer :diff-text="turn.diff_text" :changed-files="turn.changed_files" />
              </template>
              <p v-else class="quiet">Finished without changing the manuscript.<template v-if="turn.outcome"> {{ turn.outcome }}</template></p>

              <template v-if="(turn.turn_id in logs) || showsCheck(turn) || verdictOf(turn.turn_id)?.verdict === 'set_aside'" #note>
                <p v-if="verdictOf(turn.turn_id)?.verdict === 'set_aside'" class="aside-note">
                  Setting it aside does not change the file; the edit is still in {{ turn.changed_files.join(', ') }}. Ask the writer to undo it, or undo it yourself.
                </p>
                <VerificationPanel v-if="showsCheck(turn)" :session="session" :turn="turn" @close="check(turn.turn_id)" />
                <template v-if="turn.turn_id in logs">
                  <PSkeleton v-if="logs[turn.turn_id] === null && !eventsOf(turn).length" :lines="2" />
                  <TurnActivity v-else :turn="turn" :events="eventsOf(turn)" :following="isLive(turn) && write.following" />
                </template>
              </template>

              <template v-if="!isLive(turn)" #actions>
                <template v-if="proposesEdit(turn) && !verdictOf(turn.turn_id)">
                  <span data-first-act><PButton size="sm" icon="check" @click="setVerdict(turn.turn_id, 'kept')">Keep this edit</PButton></span>
                  <PButton size="sm" variant="ghost" icon="close" @click="setVerdict(turn.turn_id, 'set_aside')">Set aside</PButton>
                  <PButton size="sm" variant="ghost" icon="chat" @click="ask(turn.task_prompt)">Ask again</PButton>
                </template>
                <template v-else-if="verdictOf(turn.turn_id)?.verdict === 'set_aside'">
                  <PButton size="sm" variant="ghost" icon="chat" @click="ask(undoAsk(turn))">Ask the writer to undo it</PButton>
                  <PButton size="sm" variant="ghost" icon="refresh" @click="setVerdict(turn.turn_id, null)">Take back</PButton>
                </template>
                <template v-else-if="verdictOf(turn.turn_id)?.verdict === 'kept'">
                  <PButton size="sm" variant="ghost" icon="refresh" @click="setVerdict(turn.turn_id, null)">Take back</PButton>
                </template>
                <PButton v-else size="sm" variant="ghost" icon="chat" @click="ask(turn.task_prompt)">Ask again</PButton>
                <PButton v-if="canCheck(turn) && !checking.includes(turn.turn_id)" size="sm" variant="ghost" icon="search" @click="check(turn.turn_id)">Check it with a review</PButton>
              </template>
            </PExchange>
          </li>
        </ol>
      </section>

      <details v-if="fromReview && progress.total" ref="handoff" class="more-findings">
        <summary>Hand more findings from the review to the writer</summary>
        <HandoffPanel :session-id="sessionId" :run-id="fromReview" @launched="launched" />
      </details>

      <p v-if="failure" class="fail" role="alert">{{ failure }}</p>

      <div class="foot">
        <PSteer
          ref="steer" v-model="task" label="Instruct the writer" send-label="Send" :rows="3"
          :placeholder="`Say what to change in ${session.active_file}, for example: cut the abstract to 150 words and keep every number.`"
          :busy="!!drafting" :disabled="write.busy && !drafting" :quiet="!!move.go"
          @send="send" @stop="stop"
        />
        <p class="foot-note">The writer edits the file in this workspace. Each edit waits here for you to keep or set aside.</p>
      </div>
    </div>
  </PPage>
</template>

<style scoped>
.session {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  max-width: 960px;
  container: write-session / inline-size;
}

.path {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
}

.origin {
  font-size: var(--pn-text-sm);
}

.block {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.thread {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  margin: 0;
  padding: 0;
  list-style: none;
}

.turn {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  scroll-margin-top: var(--pn-space-6);
}

/* Your words: an ink rule, then the instruction as you wrote it. */
.asked {
  padding-left: var(--pn-space-4);
  border-left: 2px solid var(--pn-ink);
}

.asked-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px var(--pn-space-2);
  margin: 0;
  font-size: var(--pn-text-xs);
}

.asked-head b {
  color: var(--pn-ink);
  font-weight: 600;
}

.prompt {
  margin: 4px 0 0;
  max-width: 72ch;
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.prompt.long {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 4;
  line-clamp: 4;
  overflow: hidden;
}

.steps {
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-xs) var(--pn-font);
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

.steps:hover {
  color: var(--pn-text);
}

.quiet,
.partial,
.aside-note {
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.partial {
  margin-bottom: var(--pn-space-2);
  color: var(--pn-warn);
}

.more-findings {
  padding: var(--pn-space-3) 0;
  border-block: 1px solid var(--pn-border);
}

.more-findings > summary {
  cursor: pointer;
  font-weight: 500;
}

.more-findings[open] > summary {
  margin-bottom: var(--pn-space-3);
}

.fail {
  margin: 0;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-left: 2px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  font-size: var(--pn-text-sm);
}

/* Your instruction box closes the thread, where the next turn will appear. */
.foot {
  display: flex;
  flex-direction: column;
  gap: 6px;
  scroll-margin-bottom: var(--pn-space-6);
}

.foot-note {
  margin: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

@container write-session (max-width: 560px) {
  .asked {
    padding-left: var(--pn-space-3);
  }

  .foot-note {
    display: none;
  }
}
</style>
