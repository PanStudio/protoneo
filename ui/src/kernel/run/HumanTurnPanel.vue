<script setup lang="ts">
// One turn waiting for a human: a checkpoint on the run's route, drawn as the
// route draws it (an ink diamond that breathes). The human answers with the
// same contract a model answers (a form generated from the schema) or in their
// own words, which the run's clerk turns into events that cite the human's text.
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import PGate from '../ui/PGate.vue'
import PSteer from '../ui/PSteer.vue'
import PTabs from '../ui/PTabs.vue'
import type { HumanTask } from './feed'
import HumanTurnForm from './HumanTurnForm.vue'

const props = defineProps<{
  turnId: string
  who: string
  color: string
  kind: string
  task: HumanTask | null
  /** The run has a clerk, so free-text answers work. */
  clerk: boolean
  /** The console follows the event stream, which replays the turn's task. */
  live: boolean
  send: (payload: { output: Record<string, unknown> } | { text: string }) => Promise<void>
  /** Where on the route: "Step 2 of 4". */
  step?: string | null
}>()

const KIND_WORDS: Record<string, string> = {
  moderate: 'Steer the panel before it goes on',
  assess: 'Give your assessment',
  respond: 'Respond to the panel',
  vote: 'Cast your vote',
  synthesize: 'Write the synthesis',
  write: 'Write your part',
}
const title = computed(() => props.task?.label || KIND_WORDS[props.kind] || `Answer as ${props.who}`)
const where = computed(() => [props.who, props.step].filter(Boolean).join(' · '))

const mode = ref<'form' | 'text'>(props.task?.schema ? 'form' : 'text')
const tabs = computed(() => [
  { id: 'form', label: 'Fill in the form', disabled: !props.task?.schema },
  { id: 'text', label: 'Answer in your own words', disabled: !props.clerk },
])
const text = ref('')
const submitting = ref(false)
const error = ref<string | null>(null)
const violations = shallowRef<string[]>([])

function problemErrors(cause: ApiError): string[] {
  const raw = cause.problem.errors
  return Array.isArray(raw) ? raw.map((e) => (typeof e === 'string' ? e : JSON.stringify(e))) : []
}

async function submit(payload: { output: Record<string, unknown> } | { text: string }): Promise<void> {
  submitting.value = true
  error.value = null
  try {
    await props.send(payload)
    violations.value = []
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    violations.value = problemErrors(cause)
    error.value =
      cause.status === 422
        ? `The answer was refused: ${violations.value.length || 'one'} ${violations.value.length === 1 ? 'problem' : 'problems'} to fix.`
        : cause.status === 409
          ? 'This turn is no longer waiting for an answer.'
          : (cause.detail ?? cause.message)
  } finally {
    submitting.value = false
  }
}

function submitText(): void {
  if (text.value.trim()) void submit({ text: text.value.trim() })
}
</script>

<template>
  <section class="human" :aria-label="`Your turn as ${who}`">
    <PGate class="gate" :title="title" state="waiting" :step="where">
      <template v-if="task?.instructions">{{ task.instructions }}</template>
      <template v-else-if="!task && live">Loading this turn's task from the event stream.</template>
      <template v-else-if="!task">This view shows the stored record only. Open the run's live console to answer.</template>
    </PGate>
    <div v-if="task" class="answer">
      <PTabs v-model="mode" :tabs="tabs" label="How to answer" />
      <HumanTurnForm
        v-if="mode === 'form' && task.schema"
        :schema="task.schema"
        title="Your answer"
        :submitting="submitting"
        :error="error"
        :server-errors="violations"
        @submit="submit({ output: $event })"
      />
      <form v-else class="free" @submit.prevent="submitText">
        <PSteer
          v-model="text"
          label="Your answer, in your own words"
          placeholder="Write it as you would say it."
          send-label="Submit answer"
          :rows="7"
          :disabled="submitting"
          @send="submitText"
        />
        <p class="pn-faint note">The clerk records it as events that quote your words, and your text is kept as a source.</p>
        <div v-if="error" class="refused" role="alert">
          <p class="pn-error">{{ error }}</p>
          <ul v-if="violations.length">
            <li v-for="(v, i) in violations" :key="i">{{ v }}</li>
          </ul>
        </div>
      </form>
      <details v-if="task.contract" class="contract">
        <summary>What the answer must contain</summary>
        <pre>{{ task.contract }}</pre>
      </details>
      <p v-if="!clerk" class="pn-faint note">Free-text answers need a clerk participant in the run, and this run has none.</p>
    </div>
  </section>
</template>

<style scoped>
.human {
  display: flex;
  flex-direction: column;
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface-raised);
  box-shadow:
    inset 0 0 0 1.5px var(--pn-ink),
    var(--pn-shadow-control);
}

.human .gate {
  background: transparent;
  box-shadow: none;
}

/* Under the checkpoint's words: diamond lane (18px + margins) plus the gap. */
.answer {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: 0 var(--pn-space-4) var(--pn-space-4) calc(var(--pn-space-4) + 26px + var(--pn-space-4));
}

.contract summary {
  cursor: pointer;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.contract pre {
  margin: 8px 0 0;
  max-height: 280px;
  overflow: auto;
  padding: 8px;
  background: var(--pn-surface-muted);
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  white-space: pre-wrap;
}

.free {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.refused ul {
  margin: 4px 0 0;
  padding-left: 1.2em;
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
}

.note {
  font-size: var(--pn-text-xs);
}

@container (max-width: 560px) {
  .answer {
    padding-left: var(--pn-space-4);
  }
}
</style>
