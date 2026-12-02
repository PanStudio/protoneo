<script setup lang="ts">
// One writing session: a manuscript in a workspace, your instructions, and the
// writer's edits. The writer edits the file in place and every edit waits for
// you: keep it or set it aside (EditTurn draws each one). One decision leads the page and says whose
// move it is; the edits follow, oldest first, each in pencil with what it
// changed; your instruction box sits at the foot.
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import type { Move } from '../../kernel/ui/move'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision from '../../kernel/ui/PDecision.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PGone from '../../kernel/ui/PGone.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PSteer from '../../kernel/ui/PSteer.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import EditTurn from './EditTurn.vue'
import HandoffPanel from './HandoffPanel.vue'
import WriterPicker from './WriterPicker.vue'
import { chronological, isLive, plural, sessionProgress, stoppedSay, writerPhase } from './progress'
import { useWriteStore, type WriteEvent, type WriteTurn } from './store'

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

type Go = 'review' | 'retry' | 'handoff' | 'instruct'

const move = computed<Move<Go>>(() => {
  const p = progress.value
  const file = session.value?.active_file ?? 'the manuscript'
  if (p.waiting.length) {
    const n = p.waiting.length
    return {
      state: 'waiting',
      title: `Review ${plural(n, 'proposed edit')}`,
      why: `The writer changed ${file} in place. Keep each edit or set it aside; until you do, it stays unreviewed.${p.drafting ? ' The writer is drafting another meanwhile.' : ''}`,
      step: null,
      go: { id: 'review', label: n === 1 ? 'Review the edit' : 'Review the first edit', icon: 'down' },
    }
  }
  if (p.drafting) {
    return { state: 'working', eyebrow: 'The writer has it', step: null, title: 'The writer is drafting', why: null, go: null }
  }
  if (p.stopped) {
    const t = p.stopped
    return {
      state: 'blocked',
      eyebrow: t.status === 'cancelled' ? 'Stopped by you' : 'The writer stopped',
      title: 'Ask again, or change the instructions',
      why: t.status === 'cancelled' ? 'You stopped the last turn before it changed the manuscript.' : `${stoppedSay(t)} Nothing in ${file} changed.`,
      step: null,
      go: { id: 'retry', label: 'Ask again', icon: 'chat' },
    }
  }
  if (!p.total && fromReview.value && write.weaknesses.length) {
    return {
      state: 'waiting',
      title: 'Choose the findings the writer addresses',
      why: `The review left ${plural(write.weaknesses.length, 'standing finding')} on ${file}. Pick the ones to hand over; every edit the writer makes waits for you.`,
      step: null,
      go: { id: 'handoff', label: 'Choose findings', icon: 'down' },
    }
  }
  if (!p.total) {
    return {
      state: 'waiting',
      title: 'Ask for an edit',
      why: `Tell the writer what to change in ${file}. Its edits wait for you; nothing is kept until you keep it.`,
      step: null,
      go: { id: 'instruct', label: 'Instruct the writer', icon: 'edit' },
    }
  }
  const kept = p.edits.filter((t) => t.verdict === 'kept').length
  const aside = p.edits.length - kept
  return {
    state: 'done',
    title: p.edits.length ? `Every edit is reviewed: ${kept} kept, ${aside} set aside` : 'The writer made no edit to review',
    step: null,
    why: 'Ask for another edit below when you want one.',
    go: null,
  }
})

function go(id: Go): void {
  const p = progress.value
  if (id === 'review' && p.waiting[0]) reveal(p.waiting[0].turn_id)
  else if (id === 'retry' && p.stopped) ask(p.stopped.task_prompt)
  else if (id === 'handoff') revealHandoff()
  else if (id === 'instruct') steer.value?.focus()
}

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
    if (!write.writers.length) void write.loadWriters()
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
  <PPage :title="session?.active_file ?? 'Writing session'" :crumbs="[{ label: 'Sessions', to: '/write' }]" :hold="!session && !write.error">
    <template v-if="session" #meta>
      <span class="path" :title="session.workspace_path">{{ session.workspace_path }}</span>
      <span v-if="fromReview" class="origin">From <RouterLink :to="{ name: 'run', params: { runId: fromReview } }">the review it came from</RouterLink></span>
      <span v-else class="origin">From your instructions</span>
      <span class="pn-num">{{ plural(progress.edits.length, 'edit') }}</span>
    </template>

    <PGone v-if="write.missing && !session" what="writing session" :back="{ label: 'All sessions', to: { name: 'write-list' } }" untouched="Your files and other sessions are untouched." class="flat" />
    <PEmpty v-else-if="write.error && !session" title="This session did not load" tone="bad">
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
          <PButton variant="primary" :icon="move.go.icon" @click="go(move.go.id)">{{ move.go.label }}</PButton>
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
          <EditTurn
            v-for="turn in turns" :key="turn.turn_id" :turn="turn" :session="session" :phase="phase"
            :open="turn.turn_id in logs" :events="eventsOf(turn)" :loading="logs[turn.turn_id] === null" :checking="showsCheck(turn)"
            @ask="ask" @steps="toggleSteps(turn)" @check="check(turn.turn_id)"
          />
        </ol>
      </section>

      <details v-if="fromReview && progress.total" ref="handoff" class="more-findings">
        <summary>Hand more findings from the review to the writer</summary>
        <HandoffPanel :session-id="sessionId" :run-id="fromReview" @launched="launched" />
      </details>

      <p v-if="failure" class="fail" role="alert">{{ failure }}</p>

      <div class="foot pn-no-print">
        <PSteer
          ref="steer" v-model="task" label="Instruct the writer" send-label="Send" :rows="3"
          :placeholder="`Say what to change in ${session.active_file}, for example: cut the abstract to 150 words and keep every number.`"
          :busy="!!drafting" :disabled="write.busy && !drafting" :quiet="!!move.go"
          @send="send" @stop="stop"
        />
        <WriterPicker :disabled="!!drafting" />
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
  .foot-note {
    display: none;
  }
}
</style>
