<script setup lang="ts">
// Start a session: two steps of yours, then the one decision that opens it.
// Nothing runs until you instruct the writer, and every edit waits for you.
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision from '../../kernel/ui/PDecision.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PStepHead from '../../kernel/ui/PStepHead.vue'
import WorkspacePicker from './WorkspacePicker.vue'
import { useWriteStore } from './store'

const route = useRoute()
const router = useRouter()
const write = useWriteStore()
const workspace = ref('')
const file = ref('')
const linked = typeof route.query.reviewRunId === 'string' ? route.query.reviewRunId : ''
const source = ref<'review' | 'yours'>(linked ? 'review' : 'yours')
const runId = ref(linked)
const failure = ref<string | null>(null)

const reviewId = computed(() => (source.value === 'review' ? runId.value.trim() : ''))
const missing = computed(() => [!file.value && 'a manuscript file', source.value === 'review' && !reviewId.value && 'the review run'].filter((m): m is string => !!m))
const ready = computed(() => !missing.value.length)

function select(path: string, activeFile: string): void {
  workspace.value = path
  file.value = activeFile
}

async function create(): Promise<void> {
  failure.value = null
  try {
    const session = await write.createSession(workspace.value, file.value, reviewId.value || undefined)
    await router.push({ name: 'write-session', params: { sessionId: session.session_id } })
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}
</script>

<template>
  <PPage title="Start a session" :crumbs="[{ label: 'Sessions', to: '/write' }]">
    <template #lede>Choose one manuscript and say where the work comes from. The writer starts only when you instruct it, and every edit waits for you.</template>
    <div class="new">
      <ol class="guide">
        <li class="step">
          <PStepHead title="Choose the manuscript" :step="1" :of="2" :status="file ? 'Chosen' : null">
            One text file in a folder on this machine; the writer edits that file in place and nothing else.
          </PStepHead>
          <div class="body">
            <WorkspacePicker @select="select" />
          </div>
        </li>
        <li class="step">
          <PStepHead title="Say where the work comes from" :step="2" :of="2">
            A finished review can hand its standing findings to the writer, or you write the instructions yourself.
          </PStepHead>
          <div class="body sources" role="radiogroup" aria-label="Where the work comes from">
            <label :class="['pn-choice', { 'is-selected': source === 'yours' }]">
              <input v-model="source" type="radio" name="source" value="yours" />
              <span class="col">
                <b>From your instructions</b>
                <span class="pn-muted">You say what to change, one instruction at a time.</span>
              </span>
            </label>
            <label :class="['pn-choice', { 'is-selected': source === 'review' }]">
              <input v-model="source" type="radio" name="source" value="review" />
              <span class="col">
                <b>From a review</b>
                <span class="pn-muted">You pick which of its findings the writer addresses.</span>
              </span>
            </label>
            <label v-if="source === 'review'" class="f">
              <span>Review run</span>
              <input v-model="runId" class="pn-input run" placeholder="run_…" spellcheck="false" autocomplete="off" />
              <span class="pn-faint hint">{{ linked ? 'Filled in from the review you came from.' : 'The run id from a finished review of this manuscript.' }}</span>
            </label>
          </div>
        </li>
      </ol>

      <div v-if="failure" class="fail" role="alert">
        <p><b>The session did not start.</b> {{ failure }}</p>
      </div>

      <PDecision
        :state="write.busy ? 'working' : 'waiting'"
        :title="file ? `Open a session on ${file}` : 'Open a session on your manuscript'"
        :eyebrow="write.busy ? 'Opening the session' : missing.length ? `Still needed: ${missing.join(' and ')}` : undefined"
      >
        <dl class="sum">
          <dt>Manuscript</dt>
          <dd v-if="file" class="pn-mono">{{ workspace }}/{{ file }}</dd>
          <dd v-else>None chosen</dd>
          <dt>Work</dt>
          <dd v-if="source === 'review'">From the review <span class="pn-mono">{{ reviewId || '(no run yet)' }}</span>; you pick its findings next.</dd>
          <dd v-else>From your instructions; you write the first one next.</dd>
        </dl>
        <template #primary>
          <PButton variant="primary" size="lg" icon="play" :disabled="!ready" :loading="write.busy" @click="create">Start the session</PButton>
        </template>
      </PDecision>
    </div>
  </PPage>
</template>

<style scoped>
/* Two steps of yours under strong rules, then the one decision that opens the session. */
.new {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  max-width: 920px;
}

.guide {
  margin: 0;
  padding: 0;
  list-style: none;
}

.step {
  padding: var(--pn-space-5) 0 var(--pn-space-6);
  border-top: 1px solid var(--pn-border-strong);
}

.body {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-4);
}

.sources {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.f {
  grid-column: 1 / -1;
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-width: 520px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.run {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-sm);
}

.hint {
  font-weight: 400;
  font-size: var(--pn-text-xs);
}

.fail {
  padding: var(--pn-space-3) var(--pn-space-4);
  border-left: 2px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  font-size: var(--pn-text-sm);
}

.fail p {
  margin: 0;
}

.sum {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  gap: 2px var(--pn-space-3);
  margin: var(--pn-space-1) 0 0;
}

.sum dt {
  color: var(--pn-text-faint);
}

.sum dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.sum .pn-mono {
  font-size: var(--pn-text-xs);
}
</style>
