<script setup lang="ts">
// One turn waiting for a human. The human answers with the same contract a
// model answers (a form generated from the schema) or in their own words,
// which the run's clerk turns into events that cite the human's text.
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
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
}>()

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
  <section class="human pn-own--you" :aria-labelledby="`human-${turnId}`">
    <header>
      <span class="dot" :style="{ background: color }" aria-hidden="true" />
      <h2 :id="`human-${turnId}`">Waiting for you · {{ who }}</h2>
      <span class="pn-faint">{{ kind }}</span>
    </header>
    <p v-if="task?.instructions" class="pn-prose lead">{{ task.instructions }}</p>
    <details v-if="task?.contract" class="contract">
      <summary>What the answer must contain</summary>
      <pre>{{ task.contract }}</pre>
    </details>
    <p v-if="!task && live" class="pn-muted">Loading this turn's task from the event stream.</p>
    <p v-else-if="!task" class="pn-muted">This view shows the stored record only. Open the run's live console to answer.</p>
    <template v-else>
      <PTabs v-model="mode" :tabs="tabs" label="How to answer" />
      <HumanTurnForm
        v-if="mode === 'form' && task.schema"
        :schema="task.schema"
        title="Structured answer"
        :submitting="submitting"
        :error="error"
        :server-errors="violations"
        @submit="submit({ output: $event })"
      />
      <form v-else class="free" @submit.prevent="submitText">
        <p class="pn-muted">
          Write your answer as you would say it. The clerk records it as events that quote your words, and your text is kept as a source.
        </p>
        <textarea v-model="text" class="pn-input" rows="7" aria-label="Your answer" :disabled="submitting" />
        <div v-if="error" class="refused" role="alert">
          <p class="pn-error">{{ error }}</p>
          <ul v-if="violations.length">
            <li v-for="(v, i) in violations" :key="i">{{ v }}</li>
          </ul>
        </div>
        <div>
          <button type="submit" class="pn-btn" data-variant="primary" :disabled="submitting || !text.trim()">
            {{ submitting ? 'Recording' : 'Submit answer' }}
          </button>
        </div>
      </form>
      <p v-if="!clerk" class="pn-faint note">Free-text answers need a clerk participant in the run, and this run has none.</p>
    </template>
  </section>
</template>

<style scoped>
.human {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-4) var(--pn-space-5) var(--pn-space-4) calc(var(--pn-rule-own) + var(--pn-space-4));
  border: 1px solid var(--pn-border-strong);
  background: var(--pn-surface);
}

header {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

h2 {
  font-size: 15px;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.lead {
  max-width: 72ch;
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
  gap: 10px;
}

.free textarea {
  resize: vertical;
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
</style>
