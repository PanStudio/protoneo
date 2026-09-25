<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PBadge from '../../kernel/ui/PBadge.vue'
import PButton from '../../kernel/ui/PButton.vue'
import PField from '../../kernel/ui/PField.vue'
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
  <PPage title="New Write session" :crumbs="[{ label: 'Write', to: '/write' }, { label: 'New session' }]">
    <div class="new-grid">
      <section class="main">
        <div class="step"><span class="number">01</span><div><h2>Select the manuscript</h2><p>Choose the folder and text file Agent will edit. The server checks both before creating a session.</p></div></div>
        <WorkspacePicker @select="select" />
        <div v-if="file" class="selection"><PBadge tone="ok" mono>Selected</PBadge><span>{{ workspace }}/{{ file }}</span></div>
      </section>
      <aside class="side">
        <div class="step"><span class="number">02</span><div><h2>Review source</h2><p>Link a completed Review run to select its standing weaknesses. Leave this blank for your own task.</p></div></div>
        <PField label="Review run ID" optional hint="The Review job page can fill this in automatically.">
          <template #default="{ id }"><input :id="id" v-model="runId" class="pn-input" placeholder="run_…" spellcheck="false" /></template>
        </PField>
        <div class="mode"><PBadge :tone="fromReview ? 'signal' : 'neutral'">{{ fromReview ? 'Review handoff' : 'Author task' }}</PBadge><span>{{ fromReview ? 'Choose findings and preview the task after creating the session.' : 'Write your own task after creating the session.' }}</span></div>
        <p v-if="failure" class="error" role="alert">{{ failure }}</p>
        <PButton variant="primary" icon="right" :loading="write.busy" :disabled="!workspace || !file" @click="create">Create session</PButton>
      </aside>
    </div>
  </PPage>
</template>

<style scoped>
.new-grid { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(280px, .8fr); gap: 32px; align-items: start; }
.main, .side { display: flex; flex-direction: column; gap: 20px; min-width: 0; }
.side { padding: 20px; border: 1px solid var(--pn-border); background: var(--pn-surface); }
.step { display: flex; gap: 14px; align-items: flex-start; }
.step h2 { font-size: var(--pn-text-lg); }
.step p { margin-top: 6px; color: var(--pn-text-muted); font-size: var(--pn-text-sm); }
.number { color: var(--pn-accent); font: 500 var(--pn-text-sm) var(--pn-font-mono); padding-top: 3px; }
.selection, .mode { display: flex; align-items: flex-start; gap: 10px; color: var(--pn-text-muted); font-size: var(--pn-text-sm); overflow-wrap: anywhere; }
.mode { flex-direction: column; }
.error { color: var(--pn-danger); font-size: var(--pn-text-sm); }
@media (max-width: 760px) { .new-grid { grid-template-columns: 1fr; gap: 24px; } .side { padding: 16px; } }
</style>
