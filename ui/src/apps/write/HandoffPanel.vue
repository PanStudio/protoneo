<script setup lang="ts">
// Handing review findings to the writer. The findings are the panel's, in
// pencil; you tick the ones the writer should address, read the instructions
// it will get, then hand them over. The file is checked again before it starts.
import { computed, ref, watch } from 'vue'
import PCite from '../../kernel/record/PCite.vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PProvenance from '../../kernel/ui/PProvenance.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { plural } from './progress'
import { useWriteStore, type WriteTurn } from './store'

const props = defineProps<{ sessionId: string; runId: string }>()
const emit = defineEmits<{ launched: [turn: WriteTurn] }>()
const write = useWriteStore()
const selected = ref<string[]>([])
const failure = ref<string | null>(null)
const loaded = ref(false)
const ready = computed(() => selected.value.length > 0 && !write.busy)

watch(() => props.runId, async () => {
  selected.value = []
  loaded.value = false
  write.clearPreview()
  await write.loadWeaknesses(props.runId)
  loaded.value = true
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
    selected.value = []
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

const SEVERITY: Record<string, string> = { major: 'Major', minor: 'Minor', critical: 'Critical' }
function facts(item: { severity?: string | null; target_section?: string | null }): string {
  const sev = item.severity ? (SEVERITY[item.severity] ?? item.severity) : null
  return [sev, item.target_section || null].filter(Boolean).join(' · ')
}
</script>

<template>
  <div class="handoff">
    <PEmpty v-if="write.error && !write.weaknesses.length && loaded" title="The findings did not load" tone="bad">
      {{ write.error }}
      <template #actions><PButton size="sm" @click="write.loadWeaknesses(runId)">Load them again</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="!loaded" :lines="3" />
    <p v-else-if="!write.weaknesses.length" class="quiet">
      The review left no standing finding to hand over. Instruct the writer in your own words below.
    </p>
    <template v-else>
      <div class="findings pn-pencil">
        <PProvenance who="The review panel" :cost="plural(write.weaknesses.length, 'standing finding')" />
        <ul class="list" aria-label="Findings to hand to the writer">
          <li v-for="item in write.weaknesses" :key="item.event_id">
            <label :class="['finding', { on: selected.includes(item.event_id) }]">
              <input type="checkbox" :checked="selected.includes(item.event_id)" @change="toggle(item.event_id)" />
              <span class="body">
                <span class="text">{{ item.text }}</span>
                <span v-if="facts(item)" class="facts">{{ facts(item) }}</span>
                <PCite v-if="item.quotes.length" :quote="item.quotes[0]!" :status="item.verification" />
              </span>
            </label>
          </li>
        </ul>
      </div>
      <div class="controls">
        <span class="pn-num count">{{ selected.length ? `${plural(selected.length, 'finding')} picked` : 'None picked yet' }}</span>
        <PButton size="sm" icon="search" :disabled="!ready" :loading="write.busy && !write.preview" @click="preview">Read the instructions</PButton>
      </div>
      <section v-if="write.preview" class="preview pn-yours" aria-labelledby="handoff-preview">
        <header class="preview-head">
          <h3 id="handoff-preview">What the writer will be told</h3>
          <span :class="['match', { off: write.preview.source_match !== true }]">
            {{ write.preview.source_match === true ? 'The file matches the reviewed source' : write.preview.source_match === false ? 'The file differs from the reviewed source' : 'The file was not matched to the reviewed source' }}
          </span>
        </header>
        <p v-if="write.preview.source_match === false" class="warning">
          This file is not byte for byte the one the panel reviewed. Make sure it is the editable version of the same manuscript.
        </p>
        <pre>{{ write.preview.task_prompt }}</pre>
        <footer class="preview-foot">
          <span>Its edits wait for you; nothing is kept until you keep it.</span>
          <PButton size="sm" icon="send" :loading="write.busy" @click="launch">Hand them to the writer</PButton>
        </footer>
      </section>
    </template>
    <p v-if="failure" class="fail" role="alert">{{ failure }}</p>
  </div>
</template>

<style scoped>
.handoff {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.quiet {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.findings {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding-block: var(--pn-space-3);
  padding-right: var(--pn-space-3);
}

.list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.list li + li {
  border-top: 1px solid var(--pn-border);
}

/* A finding you can tick; ticked, it carries your ink edge. */
.finding {
  display: flex;
  gap: var(--pn-space-3);
  align-items: flex-start;
  padding: var(--pn-space-2) var(--pn-space-2);
  border-radius: var(--pn-radius-sm);
  cursor: pointer;
}

.finding:hover {
  background: var(--pn-surface);
}

.finding:focus-within {
  outline: var(--pn-focus-ring);
  outline-offset: -2px;
}

.finding.on {
  background: var(--pn-ink-ground);
  box-shadow: inset 2px 0 0 var(--pn-ink);
}

.finding input {
  flex: none;
  width: 16px;
  height: 16px;
  margin-top: 3px;
  accent-color: var(--pn-ink);
}

.body {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.text {
  line-height: 1.45;
}

.facts {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3);
}

.count {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

/* The instructions as you will send them: yours, raised, with the verb at the foot. */
.preview {
  overflow: hidden;
}

.preview-head,
.preview-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-2) var(--pn-space-3);
  padding: 10px var(--pn-space-4);
}

.preview-head {
  border-bottom: 1px solid var(--pn-border);
}

.preview-head h3 {
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.match {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.match.off {
  color: var(--pn-warn);
}

.preview pre {
  margin: 0;
  padding: var(--pn-space-3) var(--pn-space-4);
  max-height: 320px;
  overflow: auto;
  font: var(--pn-text-sm) / 1.55 var(--pn-font);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.preview-foot {
  align-items: center;
  border-top: 1px solid var(--pn-border);
  background: var(--pn-surface-muted);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.warning {
  margin: 0;
  padding: 10px var(--pn-space-4);
  background: var(--pn-warn-soft);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.fail {
  margin: 0;
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
