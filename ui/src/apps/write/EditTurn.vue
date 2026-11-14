<script setup lang="ts">
// One edit in a writing session: what you asked, in ink, then the writer's
// edit, drawn in pencil until you keep it or set it aside. Your verdict is
// saved with the turn on the server.
import { computed, nextTick, ref } from 'vue'
import { clockTime } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PExchange, { type ExchangeState } from '../../kernel/ui/PExchange.vue'
import type { Where } from '../../kernel/ui/PProvenance.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { formatWhen } from '../../kernel/ui/status'
import DiffViewer from './DiffViewer.vue'
import { isLive, outcomeNote, plural, proposesEdit, turnTrouble } from './progress'
import { useWriteStore, type Verdict, type WriteEvent, type WriteSession, type WriteTurn } from './store'
import TurnActivity from './TurnActivity.vue'
import VerificationPanel from './VerificationPanel.vue'

const props = defineProps<{
  turn: WriteTurn
  session: WriteSession
  phase: string | null
  /** Whether you opened the turn's steps. */
  open: boolean
  /** Its steps; empty while they load. */
  events: WriteEvent[]
  loading: boolean
  /** Whether its check by a review is shown. */
  checking: boolean
}>()
const emit = defineEmits<{ ask: [prefill: string]; steps: []; check: [] }>()
const write = useWriteStore()

const live = computed(() => isLive(props.turn))
const edits = computed(() => proposesEdit(props.turn))
const deciding = computed(() => write.deciding === props.turn.turn_id)
const unsaved = computed(() => write.verdictError[props.turn.turn_id] ?? null)
const note = computed(() => outcomeNote(props.turn.outcome))
const root = ref<HTMLElement | null>(null)

const state = computed<ExchangeState>(() => {
  const t = props.turn
  if (live.value) return 'streaming'
  if (t.verdict === 'kept') return 'accepted'
  if (t.verdict === 'set_aside') return 'rejected'
  if ((t.status === 'failed' || t.status === 'cancelled') && !edits.value) return 'error'
  return 'idle'
})

const trouble = computed(() => turnTrouble(props.turn.error))
const stopped = computed(() =>
  props.turn.status === 'cancelled' ? 'You stopped this turn before it changed anything.' : `The writer stopped without an edit. ${trouble.value.say || 'It gave no reason.'}`,
)

const WHERE = new Set<string>(['local', 'network', 'cloud'])
const where = computed<Where | null>(() => (WHERE.has(props.turn.model_locality) ? (props.turn.model_locality as Where) : null))

const cost = computed<string | null>(() => {
  const t = props.turn
  if (live.value) return null
  let added = 0
  let removed = 0
  for (const line of t.diff_text.split('\n')) {
    if (line.startsWith('+++') || line.startsWith('---')) continue
    if (line.startsWith('+')) added++
    else if (line.startsWith('-')) removed++
  }
  if (added || removed) return `+${added} −${removed} lines`
  return t.changed_files.length ? plural(t.changed_files.length, 'file') : null
})

const canCheck = computed(() => {
  const t = props.turn
  const file = props.session.active_file
  const changed = t.changed_files.includes(file) || (file.endsWith('.tex') && t.changed_files.some((path) => path.endsWith('.tex')))
  return t.status === 'completed' && changed && !write.verifications.some((v) => v.turn_id === t.turn_id)
})

// The button you pressed is replaced by its opposite; focus follows it there
// instead of falling back to the top of the page.
async function decide(verdict: Verdict | null): Promise<void> {
  await write.setVerdict(props.turn.turn_id, verdict)
  await nextTick()
  const now = document.activeElement
  if (now && now !== document.body) return
  root.value?.querySelector<HTMLElement>('[data-verdict]')?.focus()
}

function undoAsk(): string {
  const t = props.turn
  const when = clockTime(t.completed_at ?? t.created_at)
  return `Undo the edit you made${when ? ` at ${when}` : ''} to ${t.changed_files.join(', ')}: put those lines back exactly as they were.`
}
</script>

<template>
  <li :id="`turn-${turn.turn_id}`" ref="root" class="turn">
    <div class="asked">
      <p class="asked-head">
        <span class="pn-sign pn-sign--ink" aria-hidden="true" />
        <b>{{ turn.weakness_ids.length ? `You handed over ${plural(turn.weakness_ids.length, 'finding')}` : 'You asked' }}</b>
        <span class="pn-faint">{{ formatWhen(turn.created_at) }}</span>
      </p>
      <p :class="['prompt', { long: turn.task_prompt.length > 320 }]">{{ turn.task_prompt }}</p>
    </div>

    <PExchange
      kind="Edit" who="The writer" :model="turn.agent_model_id || null" :where="where" :cost="cost"
      :when="live ? null : formatWhen(turn.completed_at ?? turn.created_at)"
      :state="state" :error="state === 'error' ? stopped : null" :lines="0"
    >
      <template #aside>
        <button type="button" class="steps pn-no-print" :aria-expanded="open" @click="emit('steps')">
          {{ open ? 'Hide the steps' : 'Show the steps' }}
        </button>
      </template>

      <PWorking v-if="live" inline :label="turn.status === 'pending' ? 'Waiting to start' : `Working in ${session.active_file}`" :phase="phase" :since="turn.created_at" />
      <template v-else-if="edits">
        <p v-if="turn.status !== 'completed'" class="partial">
          {{ turn.status === 'cancelled' ? 'You stopped this turn; these changes were already written.' : `The writer stopped partway; these changes were already written. ${trouble.say || 'It gave no reason.'}` }}
        </p>
        <DiffViewer :diff-text="turn.diff_text" :changed-files="turn.changed_files" />
      </template>
      <p v-else class="quiet">Finished without changing the manuscript.{{ note ? ` ${note}` : '' }}</p>

      <template v-if="open || checking || turn.verdict === 'set_aside' || unsaved || (!live && trouble.full)" #note>
        <p v-if="unsaved" class="unsaved" role="alert"><b>Your word on this edit did not save; try again.</b> {{ unsaved }}</p>
        <p v-if="turn.verdict === 'set_aside'" class="quiet">
          Setting it aside does not change the file; the edit is still in {{ turn.changed_files.join(', ') }}. Ask the writer to undo it, or undo it yourself.
        </p>
        <details v-if="!live && trouble.full" class="printed">
          <summary>What the writer printed</summary>
          <pre class="pn-mono">{{ trouble.full }}</pre>
        </details>
        <VerificationPanel v-if="checking" :session="session" :turn="turn" @close="emit('check')" />
        <template v-if="open">
          <PSkeleton v-if="loading && !events.length" :lines="2" />
          <TurnActivity v-else :turn="turn" :events="events" :following="live && write.following" />
        </template>
      </template>

      <template v-if="!live" #actions>
        <template v-if="edits && !turn.verdict">
          <span data-first-act><PButton size="sm" icon="check" :loading="deciding" data-verdict @click="decide('kept')">Keep this edit</PButton></span>
          <PButton size="sm" variant="ghost" icon="close" :disabled="deciding" @click="decide('set_aside')">Set aside</PButton>
          <PButton size="sm" variant="ghost" icon="chat" @click="emit('ask', turn.task_prompt)">Ask again</PButton>
        </template>
        <template v-else-if="turn.verdict">
          <PButton v-if="turn.verdict === 'set_aside'" size="sm" variant="ghost" icon="chat" @click="emit('ask', undoAsk())">Ask the writer to undo it</PButton>
          <PButton size="sm" variant="ghost" icon="refresh" :loading="deciding" data-verdict @click="decide(null)">Take back</PButton>
        </template>
        <PButton v-else size="sm" variant="ghost" icon="chat" @click="emit('ask', turn.task_prompt)">Ask again</PButton>
        <PButton v-if="canCheck && !checking" size="sm" variant="ghost" icon="search" @click="emit('check')">Check it with a review</PButton>
      </template>
    </PExchange>
  </li>
</template>

<style scoped>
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
  white-space: nowrap;
  cursor: pointer;
}

.steps:hover {
  color: var(--pn-text);
}

.unsaved {
  margin: 0;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-left: 2px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.unsaved b {
  color: var(--pn-text);
  font-weight: 600;
}

.quiet,
.partial {
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.partial {
  margin-bottom: var(--pn-space-2);
  color: var(--pn-warn);
}

/* The writer's own output, kept whole for whoever needs more than the sentence above. */
.printed > summary {
  width: fit-content;
  cursor: pointer;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.printed > pre {
  max-height: 16rem;
  margin: var(--pn-space-2) 0 0;
  padding: var(--pn-space-2) var(--pn-space-3);
  overflow: auto;
  border-left: 2px solid var(--pn-border-strong);
  background: var(--pn-surface-muted);
  font-size: 12px;
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: break-word;
}

@container write-session (max-width: 560px) {
  .asked {
    padding-left: var(--pn-space-3);
  }
}
</style>
