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
    <PField label="Folder" hint="A folder on this machine the server may open. Press Enter to go there.">
      <template #default="{ id }">
        <div class="path-row">
          <input :id="id" v-model="pathInput" class="pn-input" placeholder="Choose an allowed folder" spellcheck="false" @keydown.enter.prevent="open(pathInput || undefined)" />
          <PButton icon="search" :disabled="!pathInput" @click="open(pathInput)">Go to the folder</PButton>
        </div>
      </template>
    </PField>

    <div class="browser">
      <div class="browser-head">
        <strong :class="{ path: current?.path }">{{ current?.path ?? 'Folders you may open' }}</strong>
        <PButton v-if="current?.parent" size="sm" variant="ghost" icon="left" @click="open(current.parent!)">Up one folder</PButton>
        <PButton v-else-if="current?.path" size="sm" variant="ghost" icon="left" @click="open()">Back to the roots</PButton>
      </div>
      <PSkeleton v-if="loading && !current" :lines="4" class="pad" />
      <PEmpty v-else-if="error" title="This folder did not open" tone="bad">{{ error }}</PEmpty>
      <PEmpty v-else-if="!current?.directories.length && !current?.files.length" title="No manuscript here." icon="document">
        The writer edits text files such as .tex or .md. Open another folder; a PDF needs its text source.
      </PEmpty>
      <ul v-else class="entries">
        <li v-for="folder in current?.directories" :key="folder.path">
          <button type="button" class="entry" @click="open(folder.path)">
            <PIcon class="symbol" name="right" :size="14" /><span>{{ folder.name }}</span><small>Folder</small>
          </button>
        </li>
        <li v-for="f in current?.files" :key="f.path">
          <button type="button" :class="['entry', { selected: chosen === f.name }]" :aria-pressed="chosen === f.name" @click="pick(f.name)">
            <PIcon class="symbol" :name="chosen === f.name ? 'check' : 'document'" :size="14" /><span>{{ f.name }}</span><small>{{ chosen === f.name ? 'Your manuscript' : 'Text file' }}</small>
          </button>
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.picker {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.path-row {
  display: flex;
  gap: var(--pn-space-2);
}

.path-row input {
  flex: 1;
  min-width: 0;
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-sm);
}

.browser {
  overflow: hidden;
  min-height: 210px;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.browser-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3);
  min-height: 44px;
  padding: 6px var(--pn-space-2) 6px var(--pn-space-4);
  border-bottom: 1px solid var(--pn-border);
}

.browser-head strong {
  font: 600 var(--pn-text-sm) var(--pn-font);
  overflow-wrap: anywhere;
}

.browser-head strong.path {
  font: 500 var(--pn-text-sm) var(--pn-font-mono);
}

.pad {
  padding: var(--pn-space-4);
}

.entries {
  max-height: 310px;
  margin: 0;
  padding: 0;
  overflow: auto;
  list-style: none;
}

.entries li + li {
  border-top: 1px solid var(--pn-border);
}

.entry {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--pn-space-2);
  width: 100%;
  min-height: 44px;
  padding: 9px var(--pn-space-4);
  border: 0;
  background: transparent;
  color: var(--pn-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.entry:hover {
  background: var(--pn-surface-muted);
}

.entry:focus-visible {
  outline: var(--pn-focus-ring);
  outline-offset: -2px;
}

/* The file you chose is yours: ink ground and ink edge. */
.entry.selected {
  background: var(--pn-ink-ground);
  box-shadow: inset 2px 0 0 var(--pn-ink);
  font-weight: 600;
}

.entry.selected small,
.entry.selected .symbol {
  color: var(--pn-ink);
}

.entry span {
  overflow-wrap: anywhere;
}

.entry small {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.symbol {
  color: var(--pn-text-faint);
}

@media (max-width: 500px) {
  .path-row {
    flex-wrap: wrap;
  }

  .path-row input {
    flex-basis: 100%;
  }
}
</style>
