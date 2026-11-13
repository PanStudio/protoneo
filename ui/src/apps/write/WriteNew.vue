<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PButton from '../../kernel/ui/PButton.vue'
import PField from '../../kernel/ui/PField.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PPage from '../../kernel/ui/PPage.vue'
import WorkspacePicker from './WorkspacePicker.vue'
import { useWriteStore } from './store'

const route = useRoute()
const router = useRouter()
const write = useWriteStore()
const workspace = ref('')
const file = ref('')
const runId = ref(typeof route.query.reviewRunId === 'string' ? route.query.reviewRunId : '')
const fromReview = computed(() => !!runId.value.trim())
const failure = ref<string | null>(null)

function select(path: string, activeFile: string): void {
  workspace.value = path
  file.value = activeFile
}

async function create(): Promise<void> {
  failure.value = null
  try {
    const session = await write.createSession(workspace.value, file.value, runId.value.trim() || undefined)
    await router.push({ name: 'write-session', params: { sessionId: session.session_id } })
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}
</script>

<template>
  <PPage title="Start a Write session" :crumbs="[{ label: 'Write', to: '/write' }]">
    <div class="pn-flow">
      <div class="pn-steps">
        <section class="pn-step">
          <h2><span class="pn-step-n">1</span>Select the manuscript</h2>
          <p>Choose the workspace folder and editable text file. Both stay on this machine.</p>
          <WorkspacePicker @select="select" />
        </section>
        <section class="pn-step">
          <h2><span class="pn-step-n">2</span>Link a review run</h2>
          <p>Connect a completed Review run to pick from its standing weaknesses, or leave blank to write your own task.</p>
          <PField label="Review run ID" optional hint="Filled automatically when opened from a Review job.">
            <template #default="{ id }">
              <input :id="id" v-model="runId" class="pn-input pn-mono run" placeholder="run_…" spellcheck="false" />
            </template>
          </PField>
        </section>
      </div>
      <POwn by="you" label="Your choices" class="pn-slip">
        <dl>
          <dt>Manuscript</dt>
          <dd v-if="file" class="pn-mono path">{{ workspace }}/{{ file }}</dd>
          <dd v-else class="pn-faint">None chosen</dd>
          <dt>Task</dt>
          <dd>
            <POwn :by="fromReview ? 'panel' : 'you'" inline>{{ fromReview ? 'From review findings' : 'Your task' }}</POwn>
            <span class="mode">{{ fromReview ? 'Pick findings and preview the task after creating the session.' : 'Write your own task after creating the session.' }}</span>
          </dd>
        </dl>
        <p v-if="failure" class="error" role="alert">{{ failure }}</p>
        <PButton variant="primary" size="lg" icon-right="right" :loading="write.busy" :disabled="!workspace || !file" @click="create">
          Create session
        </PButton>
      </POwn>
    </div>
  </PPage>
</template>

<style scoped>
.run {
  max-width: 420px;
}

.path {
  font-size: var(--pn-text-xs);
}

.mode {
  display: block;
  margin-top: 2px;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.error {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
