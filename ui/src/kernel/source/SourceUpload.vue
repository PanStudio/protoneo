<script setup lang="ts">
// Drop or pick one or more files; each becomes a source and is followed
// through parsing. Emits `ready` per parsed source.
import { ref } from 'vue'
import { ApiError } from '../api/problem'
import { ACCEPTED_EXTENSIONS, isAccepted, useSourcesStore } from '../stores/sources'
import PIcon from '../ui/PIcon.vue'
import PProgress from '../ui/PProgress.vue'
import PStatus from '../ui/PStatus.vue'
import type { SourceInfo } from './adapters'

withDefaults(defineProps<{ multiple?: boolean; compact?: boolean }>(), { multiple: true })
const emit = defineEmits<{ ready: [source: SourceInfo]; failed: [source: SourceInfo] }>()

interface Item {
  key: number
  name: string
  size: number
  source: SourceInfo | null
  problem: string | null
}

const sources = useSourcesStore()
const items = ref<Item[]>([])
const over = ref(false)
const input = ref<HTMLInputElement | null>(null)
let nextKey = 1

const size = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`)

function patch(key: number, change: Partial<Item>): void {
  items.value = items.value.map((i) => (i.key === key ? { ...i, ...change } : i))
}

async function uploadOne(file: File): Promise<void> {
  const key = nextKey++
  items.value = [...items.value, { key, name: file.name, size: file.size, source: null, problem: null }]
  if (!isAccepted(file.name)) {
    patch(key, { problem: `Not a supported file. Use ${ACCEPTED_EXTENSIONS.join(', ')}.` })
    return
  }
  try {
    const source = await sources.upload(file, { onUpdate: (s) => patch(key, { source: s }) })
    if (source.status === 'ready') emit('ready', source)
    else {
      patch(key, { problem: source.error ?? `Parsing ended with status ${source.status}.` })
      emit('failed', source)
    }
  } catch (cause) {
    patch(key, { problem: cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause) })
  }
}

function take(files: FileList | null | undefined): void {
  for (const f of Array.from(files ?? [])) void uploadOne(f)
  if (input.value) input.value.value = ''
}

function onDrop(e: DragEvent): void {
  over.value = false
  take(e.dataTransfer?.files)
}
</script>

<template>
  <div class="upload">
    <label
      :class="['zone', { over, compact }]"
      @dragover.prevent="over = true"
      @dragleave="over = false"
      @drop.prevent="onDrop"
    >
      <input ref="input" type="file" :multiple="multiple" :accept="ACCEPTED_EXTENSIONS.join(',')" class="pn-sr-only" @change="take(($event.target as HTMLInputElement).files)" />
      <PIcon name="upload" :size="20" />
      <span class="big">Drop files here, or <span class="link">choose files</span></span>
      <span class="pn-faint hint">PDF, Markdown, plain text, or LaTeX as .tex or a project .zip. Files stay on this machine.</span>
    </label>
    <ul v-if="items.length" class="files">
      <li v-for="i in items" :key="i.key" class="file">
        <span class="name">{{ i.source?.title || i.name }}</span>
        <span class="pn-faint pn-mono size">{{ size(i.size) }}</span>
        <PStatus v-if="i.problem" status="failed" label="Stopped" />
        <PStatus v-else-if="!i.source" status="running" label="Uploading" />
        <PStatus
          v-else
          :status="i.source.status === 'ready' ? 'ready' : i.source.status === 'failed' ? 'failed' : 'parsing'"
          :label="i.source.status === 'ready' ? 'Ready' : i.source.status === 'failed' ? 'Stopped' : 'Reading document'"
        />
        <PProgress
          v-if="!i.problem && (!i.source || (i.source.status !== 'ready' && i.source.status !== 'failed'))"
          class="prog"
          :label="!i.source ? 'Uploading file' : 'Reading pages and figures'"
        />
        <p v-if="i.problem" class="problem" role="alert">{{ i.problem }}</p>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.upload {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.zone {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 28px 16px;
  border: 1.5px dashed var(--pn-border-control);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  text-align: center;
  cursor: pointer;
  transition:
    background 120ms var(--pn-ease),
    border-color 120ms var(--pn-ease);
}

.zone.compact {
  padding: 16px;
}

.zone:hover,
.zone.over {
  border-color: var(--pn-text);
  background: var(--pn-surface-muted);
}

.zone:focus-within {
  outline: 2px solid var(--pn-accent);
}

.big {
  font-weight: 500;
}

.link {
  color: var(--pn-text);
  text-decoration: underline;
}

.hint {
  font-size: var(--pn-text-sm);
}

.files {
  list-style: none;
  margin: 0;
  padding: 0;
}

.file {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  gap: 12px;
  align-items: center;
  padding: 8px 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
}

.problem,
.prog {
  grid-column: 1 / -1;
}

.problem {
  color: var(--pn-danger);
}
</style>
