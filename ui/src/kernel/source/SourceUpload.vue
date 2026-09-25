<script setup lang="ts">
// Uploads one file as a source and waits for parsing to finish.
import { ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { ACCEPTED_EXTENSIONS, isAccepted, useSourcesStore } from '../stores/sources'
import type { SourceInfo } from './adapters'

const emit = defineEmits<{ ready: [source: SourceInfo]; failed: [source: SourceInfo] }>()

const sources = useSourcesStore()
const current = shallowRef<SourceInfo | null>(null)
const busy = ref(false)
const problem = ref<string | null>(null)
const input = ref<HTMLInputElement | null>(null)

async function pick(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  problem.value = null
  current.value = null
  if (!isAccepted(file.name)) {
    problem.value = `Choose a ${ACCEPTED_EXTENSIONS.join(', ')} file.`
    return
  }
  busy.value = true
  try {
    const source = await sources.upload(file, { onUpdate: (s) => (current.value = s) })
    if (source.status === 'ready') emit('ready', source)
    else {
      problem.value = source.error ?? `Parsing ended with status ${source.status}.`
      emit('failed', source)
    }
  } catch (cause) {
    problem.value = cause instanceof ApiError ? cause.message : String(cause)
  } finally {
    busy.value = false
    if (input.value) input.value.value = ''
  }
}
</script>

<template>
  <div class="upload">
    <label class="pick" :class="{ busy }">
      <input ref="input" type="file" :accept="ACCEPTED_EXTENSIONS.join(',')" :disabled="busy" @change="pick" />
      <span>{{ busy ? 'Uploading' : 'Upload a file' }}</span>
      <span class="hint">PDF, Markdown, text, LaTeX (.tex or .zip)</span>
    </label>
    <p v-if="busy && current" class="status">{{ current.title }}: {{ current.status }}</p>
    <p v-if="problem" class="error" role="alert">{{ problem }}</p>
  </div>
</template>

<style scoped>
.upload {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.pick {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--pn-space-4);
  border: 1px dashed var(--pn-border-strong);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  cursor: pointer;
}

.pick.busy {
  cursor: progress;
  opacity: 0.7;
}

.pick input {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
}

.pick span:first-of-type {
  font-weight: 600;
  color: var(--pn-accent);
}

.hint,
.status {
  margin: 0;
  font-size: 12px;
  color: var(--pn-text-muted);
}

.error {
  margin: 0;
  color: var(--pn-danger);
  font-size: 13px;
}
</style>
