<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PField from '../../kernel/ui/PField.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { useWriteStore } from './store'

const emit = defineEmits<{ select: [workspace: string, file: string] }>()
const write = useWriteStore()
const pathInput = ref('')
const chosen = ref('')
const loading = ref(false)
const error = ref<string | null>(null)
const current = computed(() => write.browseResult)

async function open(path?: string): Promise<void> {
  loading.value = true
  error.value = null
  chosen.value = ''
  try {
    const result = await write.browse(path)
    pathInput.value = result.path ?? ''
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    loading.value = false
  }
}

function pick(file: string): void {
  chosen.value = file
  if (current.value?.path) emit('select', current.value.path, file)
}

onMounted(() => void open())
</script>

<template>
  <div class="picker">
    <PField label="Workspace path" hint="Browse a folder on this server. Write can edit text manuscripts there.">
      <template #default="{ id }">
        <div class="path-row">
          <input :id="id" v-model="pathInput" class="pn-input" placeholder="Choose an allowed folder" @keydown.enter.prevent="open(pathInput || undefined)" />
          <PButton icon="search" :disabled="!pathInput" @click="open(pathInput)">Open</PButton>
        </div>
      </template>
    </PField>

    <div class="browser">
      <div class="browser-head">
        <strong :class="{ path: current?.path }">{{ current?.path ?? 'Allowed roots' }}</strong>
        <PButton v-if="current?.parent" size="sm" variant="ghost" icon="left" @click="open(current.parent!)">Up</PButton>
        <PButton v-else-if="current?.path" size="sm" variant="ghost" icon="left" @click="open()">Roots</PButton>
      </div>
      <PSkeleton v-if="loading && !current" :lines="4" class="pad" />
      <PEmpty v-else-if="error" title="Could not open this folder" tone="bad" icon="alert">{{ error }}</PEmpty>
      <PEmpty v-else-if="!current?.directories.length && !current?.files.length" title="No manuscript files here" icon="document">
        Open another folder or enter its server path above. PDF files need an editable text source for Write.
      </PEmpty>
      <div v-else class="entries">
        <button v-for="folder in current?.directories" :key="folder.path" type="button" class="entry" @click="open(folder.path)">
          <PIcon class="symbol" name="right" :size="14" /><span>{{ folder.name }}</span><small>Folder</small>
        </button>
        <button v-for="file in current?.files" :key="file.path" type="button" :class="['entry', { selected: chosen === file.name }]" @click="pick(file.name)">
          <PIcon class="symbol" name="document" :size="14" /><span>{{ file.name }}</span><small>{{ chosen === file.name ? 'Selected' : 'Text file' }}</small>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 16px; }
.path-row { display: flex; gap: 8px; }
.path-row input { flex: 1; min-width: 0; font-family: var(--pn-font-mono); font-size: var(--pn-text-sm); }
.browser { overflow: hidden; border: 1px solid var(--pn-border); border-radius: var(--pn-radius-md); background: var(--pn-surface); min-height: 210px; }
.browser-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 44px; padding: 6px 8px 6px 16px; border-bottom: 1px solid var(--pn-border); background: var(--pn-bg); }
.browser-head strong { font: 600 var(--pn-text-sm) var(--pn-font); overflow-wrap: anywhere; }
.browser-head strong.path { font: 500 var(--pn-text-sm) var(--pn-font-mono); }
.pad { padding: 16px; }
.entries { max-height: 310px; overflow: auto; }
.entry { display: grid; grid-template-columns: 18px minmax(0, 1fr) auto; width: 100%; align-items: center; gap: 8px; min-height: 44px; padding: 9px 16px; border: 0; border-bottom: 1px solid var(--pn-border); background: transparent; color: var(--pn-text); text-align: left; cursor: pointer; font: inherit; }
.entry:hover { background: var(--pn-surface-muted); }
.entry.selected { background: var(--pn-surface-muted); box-shadow: inset var(--pn-rule-own) 0 0 var(--pn-own-you); font-weight: 500; }
.entry span { overflow-wrap: anywhere; }
.entry small { color: var(--pn-text-faint); font-size: var(--pn-text-xs); }
.symbol { color: var(--pn-text-faint); }
.entry:last-child { border-bottom: 0; }
@media (max-width: 500px) { .path-row { flex-wrap: wrap; } .path-row input { flex-basis: 100%; } }
</style>
