<script setup lang="ts">
// Asks once for the venue's offline file when the job has no packet. Giving it
// is your act, so the prompt sits on your ground with a dashed ink rule.
import { ref } from 'vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
import type { FormBlock } from './api'

const props = defineProps<{ blocks: readonly FormBlock[] }>()
const emit = defineEmits<{ file: [text: string, submission: string | null] }>()
const picked = ref<string | null>(null)
const text = ref<string | null>(null)

async function onFile(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  text.value = await file.text()
  emit('file', text.value, null)
}

function pick(): void {
  if (picked.value && text.value) emit('file', text.value, picked.value)
}
</script>

<template>
  <section class="prompt pn-no-print" aria-label="Offline review file">
    <p><span class="pn-sign pn-sign--ink" aria-hidden="true" /><span>Give the venue's offline review file once. The form you complete here is written into it.</span></p>
    <label class="file">
      <input type="file" accept=".txt,text/plain" aria-label="Offline review file" @change="onFile" />
      <PIcon name="upload" :size="15" />
      <span>Choose file</span>
    </label>
    <form v-if="props.blocks.length" class="blocks" @submit.prevent="pick">
      <span class="pn-label">Submission this review fills</span>
      <label v-for="b in props.blocks" :key="b.submission" class="pn-check">
        <input v-model="picked" type="radio" name="block" :value="b.submission" />
        <span><span class="pn-mono">{{ b.submission }}</span> {{ b.title }}</span>
      </label>
      <PButton size="sm" type="submit" :disabled="!picked">Use this submission</PButton>
    </form>
  </section>
</template>

<style scoped>
.prompt {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-4);
  padding: var(--pn-space-3) var(--pn-space-4);
  border: 1px dashed var(--pn-ink-line);
  border-radius: var(--pn-radius-md);
  background: var(--pn-ink-ground);
  font-size: var(--pn-text-sm);
}

.prompt > p {
  flex: 1 1 280px;
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 0;
}

.prompt > p .pn-sign {
  flex: none;
}

.file {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: var(--pn-control-height);
  padding: 0 14px;
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  box-shadow: var(--pn-shadow-control);
  font-weight: 500;
  cursor: pointer;
}

.file:hover {
  background: var(--pn-surface-muted);
}

.file:focus-within {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}

.file input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}

.blocks {
  flex-basis: 100%;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
}
</style>
