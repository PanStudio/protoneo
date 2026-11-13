<script setup lang="ts">
// One terminal command, ready to paste: a quiet mono line with a prompt mark
// and a copy button that says when it worked. For the few steps that happen
// outside the browser, so a first-timer never has to retype them.
import { onBeforeUnmount, ref } from 'vue'
import PIcon from '../ui/PIcon.vue'

const props = defineProps<{ command: string; label?: string }>()

const copied = ref<'yes' | 'no' | null>(null)
let timer: ReturnType<typeof setTimeout> | undefined

async function copy(): Promise<void> {
  try {
    await navigator.clipboard.writeText(props.command)
    copied.value = 'yes'
  } catch {
    copied.value = 'no'
  }
  clearTimeout(timer)
  timer = setTimeout(() => (copied.value = null), 1800)
}

onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <div class="cmd">
    <code class="line"><span class="prompt" aria-hidden="true">$</span>{{ command }}</code>
    <button type="button" class="copy" :aria-label="`Copy ${label ?? 'the command'}`" @click="copy">
      <PIcon :name="copied === 'yes' ? 'check' : 'copy'" :size="13" />
      <span aria-live="polite">{{ copied === 'yes' ? 'Copied' : copied === 'no' ? 'Select it' : 'Copy' }}</span>
    </button>
  </div>
</template>

<style scoped>
.cmd {
  display: flex;
  align-items: stretch;
  max-width: 100%;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface-muted);
  overflow: hidden;
}

.line {
  flex: 1;
  min-width: 0;
  padding: 6px 10px;
  background: none;
  border-radius: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  user-select: all;
}

.prompt {
  margin-right: 0.6ch;
  color: var(--pn-text-faint);
  user-select: none;
}

.copy {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 0 10px;
  border: 0;
  border-left: 1px solid var(--pn-border);
  background: var(--pn-surface);
  color: var(--pn-text-muted);
  font: inherit;
  font-size: var(--pn-text-xs);
  cursor: pointer;
}

.copy:hover {
  color: var(--pn-text);
}

.copy:focus-visible {
  outline: var(--pn-focus-ring);
  outline-offset: calc(-1 * var(--pn-focus-ring-width));
}
</style>
