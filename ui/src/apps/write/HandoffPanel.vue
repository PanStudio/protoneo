<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import PBadge from '../../kernel/ui/PBadge.vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { useWriteStore, type WriteTurn } from './store'

const props = defineProps<{ sessionId: string; runId: string }>()
const emit = defineEmits<{ launched: [turn: WriteTurn] }>()
const write = useWriteStore()
const selected = ref<string[]>([])
const failure = ref<string | null>(null)
const ready = computed(() => selected.value.length > 0 && !write.busy)

watch(() => props.runId, () => {
  selected.value = []
  write.clearPreview()
  void write.loadWeaknesses(props.runId)
}, { immediate: true })

function toggle(id: string): void {
  selected.value = selected.value.includes(id)
    ? selected.value.filter((item) => item !== id)
    : [...selected.value, id]
  write.clearPreview()
  failure.value = null
}

async function preview(): Promise<void> {
  failure.value = null
  try {
    await write.previewHandoff(props.sessionId, props.runId, selected.value)
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

async function launch(): Promise<void> {
  failure.value = null
  try {
    emit('launched', await write.launchHandoff(props.sessionId))
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}
</script>

<template>
  <div class="handoff">
    <div class="intro"><h2>Review findings</h2><p>Select the standing weaknesses to address in this turn. The task preview includes their source quotes and suggested actions.</p><RouterLink :to="{ name: 'run', params: { runId } }">Open origin run</RouterLink></div>
    <PEmpty v-if="write.error && !write.weaknesses.length" title="Could not load findings" tone="bad" icon="alert">{{ write.error }}<template #actions><PButton size="sm" @click="write.loadWeaknesses(runId)">Retry</PButton></template></PEmpty>
    <PSkeleton v-else-if="write.loading" :lines="5" />
    <PEmpty v-else-if="!write.weaknesses.length" title="No standing weaknesses" icon="check">This Review run has no current weakness to hand off. Start a separate session for an author task.</PEmpty>
    <div v-else class="findings">
      <label v-for="item in write.weaknesses" :key="item.event_id" :class="['finding', { active: selected.includes(item.event_id) }]">
        <input type="checkbox" :checked="selected.includes(item.event_id)" @change="toggle(item.event_id)" />
        <span class="body"><span class="heading"><strong>{{ item.text }}</strong><PBadge v-if="item.severity" tone="signal" mono>{{ item.severity }}</PBadge></span><span class="meta">{{ item.target_section || 'Section unspecified' }} · {{ item.verification }}</span><span v-if="item.quotes.length" class="quote">“{{ item.quotes[0] }}”</span></span>
      </label>
    </div>
    <div v-if="write.weaknesses.length" class="controls"><span>{{ selected.length }} selected</span><PButton icon="search" :disabled="!ready" :loading="write.busy" @click="preview">Preview exact task</PButton></div>
    <section v-if="write.preview" class="preview" aria-labelledby="preview-title">
      <div class="preview-head"><h3 id="preview-title">Task preview</h3><PBadge :tone="write.preview.source_match === true ? 'ok' : 'warn'">{{ write.preview.source_match === true ? 'Source matches' : write.preview.source_match === false ? 'Source differs' : 'Source not matched' }}</PBadge></div>
      <p v-if="write.preview.source_match === false" class="warning">The selected file does not byte-match the ingested Review source. Confirm it is the editable version of this manuscript.</p>
      <pre>{{ write.preview.task_prompt }}</pre>
      <div class="preview-foot"><span>The file is checked again before Agent starts.</span><PButton variant="primary" icon="play" :loading="write.busy" @click="launch">Start turn</PButton></div>
    </section>
    <p v-if="failure" class="error" role="alert">{{ failure }}</p>
  </div>
</template>

<style scoped>
.handoff { display: flex; flex-direction: column; gap: 16px; }
.intro h2 { font-size: var(--pn-text-lg); }
.intro p { margin-top: 5px; color: var(--pn-text-muted); }
.intro a { display: inline-block; margin-top: 8px; font-size: var(--pn-text-sm); }
.findings { display: flex; flex-direction: column; border-top: 1px solid var(--pn-border); }
.finding { display: flex; gap: 12px; align-items: flex-start; padding: 14px 10px; border-bottom: 1px solid var(--pn-border); cursor: pointer; }
.finding:hover, .finding.active { background: var(--pn-surface-muted); }
.finding.active { box-shadow: inset 3px 0 var(--pn-signal); }
.finding input { margin-top: 3px; accent-color: var(--pn-signal); }
.body { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
.heading { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.heading strong { font-weight: 600; }
.meta { color: var(--pn-text-faint); font: var(--pn-text-sm) var(--pn-font-mono); }
.quote { color: var(--pn-text-muted); font-family: var(--pn-font-read); font-style: italic; }
.controls, .preview-foot, .preview-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.controls span, .preview-foot span { color: var(--pn-text-faint); font-size: var(--pn-text-sm); }
.preview { border: 1px solid var(--pn-border-strong); background: var(--pn-surface); }
.preview-head { padding: 12px 16px; border-bottom: 1px solid var(--pn-border); }
.preview-head h3 { font-size: var(--pn-text-lg); }
.preview pre { white-space: pre-wrap; overflow-wrap: anywhere; padding: 16px; margin: 0; max-height: 420px; overflow: auto; font: var(--pn-text-sm) / 1.55 var(--pn-font-mono); }
.preview-foot { padding: 12px 16px; border-top: 1px solid var(--pn-border); background: var(--pn-surface-muted); }
.warning { padding: 10px 16px; color: var(--pn-warn); background: var(--pn-warn-soft); font-size: var(--pn-text-sm); }
.error { color: var(--pn-danger); font-size: var(--pn-text-sm); }
</style>
