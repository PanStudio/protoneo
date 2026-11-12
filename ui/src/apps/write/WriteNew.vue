<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PBadge from '../../kernel/ui/PBadge.vue'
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
    <div class="new-grid">
      <section class="main">
        <div class="step pn-section-rule">
          <span class="number">1</span>
          <div>
            <h2>Select the manuscript</h2>
            <p>Choose the workspace folder and editable text file. Both stay on this machine.</p>
          </div>
        </div>
        <WorkspacePicker @select="select" />
        <div v-if="file" class="selection">
          <PBadge tone="ok">Selected</PBadge>
          <span class="pn-mono">{{ workspace }}/{{ file }}</span>
        </div>
      </section>
      <aside class="side">
        <POwn by="you" label="Yours · session setup" class="setup-box">
          <div class="step">
            <span class="number">2</span>
            <div>
              <h2>Link a review run</h2>
              <p>Connect a completed Review run to pick from its standing weaknesses, or leave blank to write your own task.</p>
            </div>
          </div>
          <PField label="Review run ID" optional hint="Filled automatically when opened from a Review job.">
            <template #default="{ id }">
              <input :id="id" v-model="runId" class="pn-input pn-mono" placeholder="run_…" spellcheck="false" />
            </template>
          </PField>
          <div class="mode">
            <POwn :by="fromReview ? 'panel' : 'you'" inline>{{ fromReview ? 'From review findings' : 'Your task' }}</POwn>
            <span>{{ fromReview ? 'Pick findings and preview the task after creating the session.' : 'Write your own task after creating the session.' }}</span>
          </div>
          <p v-if="failure" class="error" role="alert">{{ failure }}</p>
          <PButton variant="primary" icon="right" :loading="write.busy" :disabled="!workspace || !file" @click="create">
            Create session
          </PButton>
        </POwn>
      </aside>
    </div>
  </PPage>
</template>

<style scoped>
.new-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(280px, 0.8fr);
  gap: var(--pn-space-6);
  align-items: start;
}

.main,
.side,
.setup-box :deep(.body) {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}

.side {
  padding: var(--pn-space-4);
  border: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

.step {
  display: flex;
  gap: var(--pn-space-3);
  align-items: flex-start;
}

.step h2 {
  font-size: var(--pn-text-lg);
}

.step p {
  margin-top: var(--pn-space-1);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.number {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex: none;
  background: var(--pn-text);
  color: var(--pn-on-strong);
  font: 600 var(--pn-text-xs) var(--pn-font-mono);
}

.selection,
.mode {
  display: flex;
  align-items: flex-start;
  gap: var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  overflow-wrap: anywhere;
}

.mode {
  flex-direction: column;
}

.error {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

@media (max-width: 760px) {
  .new-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-5);
  }
}
</style>
