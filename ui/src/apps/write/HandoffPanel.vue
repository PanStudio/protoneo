<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import PCite from '../../kernel/record/PCite.vue'
import PBadge from '../../kernel/ui/PBadge.vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import POwn from '../../kernel/ui/POwn.vue'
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
    <div class="pn-section-head">
      <div>
        <h2>Standing findings</h2>
        <p>Pick the panel's weaknesses to address in this turn. The task carries their quoted passages.</p>
      </div>
      <RouterLink :to="{ name: 'run', params: { runId } }">Open origin run</RouterLink>
    </div>
    <PEmpty v-if="write.error && !write.weaknesses.length" title="Could not load findings" tone="bad">
      {{ write.error }}
      <template #actions><PButton size="sm" variant="primary" @click="write.loadWeaknesses(runId)">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="write.loading" :lines="5" />
    <PEmpty v-else-if="!write.weaknesses.length" title="No standing weaknesses">
      This Review run has no open weakness to hand off. Start a separate session for your own task.
    </PEmpty>
    <div v-else class="findings">
      <label
        v-for="item in write.weaknesses"
        :key="item.event_id"
        :class="['finding', 'pn-choice', { 'is-selected': selected.includes(item.event_id) }]"
      >
        <input type="checkbox" :checked="selected.includes(item.event_id)" @change="toggle(item.event_id)" />
        <span class="body">
          <span class="heading">
            <strong>{{ item.text }}</strong>
            <PBadge v-if="item.severity" tone="warn">{{ item.severity }}</PBadge>
          </span>
          <span class="meta">{{ item.target_section || 'Section unspecified' }}</span>
          <PCite v-if="item.quotes.length" :quote="item.quotes[0]!" :status="item.verification" />
        </span>
      </label>
    </div>
    <div v-if="write.weaknesses.length" class="controls">
      <span class="pn-num">{{ selected.length }} selected</span>
      <PButton :variant="write.preview ? 'secondary' : 'primary'" icon="search" :disabled="!ready" :loading="write.busy" @click="preview">
        Preview task
      </PButton>
    </div>
    <POwn v-if="write.preview" by="panel" label="Panel · task preview" class="preview-own">
      <section class="preview" aria-labelledby="preview-title">
        <div class="preview-head">
          <h3 id="preview-title">Task preview</h3>
          <PBadge :tone="write.preview.source_match === true ? 'neutral' : 'warn'">
            {{ write.preview.source_match === true ? 'Source matches' : write.preview.source_match === false ? 'Source differs' : 'Source not matched' }}
          </PBadge>
        </div>
        <p v-if="write.preview.source_match === false" class="warning">
          The selected file does not byte-match the ingested Review source. Confirm it is the editable version of this manuscript.
        </p>
        <pre>{{ write.preview.task_prompt }}</pre>
        <div class="preview-foot">
          <span>The file is checked again before the turn starts.</span>
          <PButton variant="primary" icon="play" :loading="write.busy" @click="launch">Start turn</PButton>
        </div>
      </section>
    </POwn>
    <p v-if="failure" class="error" role="alert">{{ failure }}</p>
  </div>
</template>

<style scoped>
.handoff {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.findings {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.finding {
  gap: var(--pn-space-3);
}

.body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.heading {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
  line-height: 1.4;
}

.heading strong {
  font-weight: 550;
}

.meta {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.controls,
.preview-foot,
.preview-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.controls span,
.preview-foot span {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

/* The task the writer will get, as one sheet with its verb along the foot. */
.preview {
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  overflow: hidden;
}

.preview-head {
  padding: 12px var(--pn-space-4);
  border-bottom: 1px solid var(--pn-border);
}

.preview-head h3 {
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.preview pre {
  margin: 0;
  padding: var(--pn-space-4);
  max-height: 420px;
  overflow: auto;
  font: var(--pn-text-sm) / 1.55 var(--pn-font);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.preview-foot {
  padding: 10px var(--pn-space-4);
  border-top: 1px solid var(--pn-border);
  background: var(--pn-surface-muted);
}

.warning {
  padding: 10px var(--pn-space-4);
  background: var(--pn-warn-soft);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.error {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
