<script setup lang="ts">
// The text box for a note or a question: Ctrl or Cmd with Enter sends, Escape
// cancels. The one primary button is the verb.
import { nextTick, onMounted, ref } from 'vue'
import PButton from '../ui/PButton.vue'

const props = withDefaults(
  defineProps<{
    verb: string
    label: string
    placeholder?: string
    busy?: boolean
    max?: number
    autofocus?: boolean
    rows?: number
    /** False where there is nothing to close: the second button then only clears the words. */
    cancel?: boolean
    icon?: string
  }>(),
  { placeholder: '', busy: false, max: 20000, autofocus: false, rows: 4, cancel: true, icon: undefined },
)
const emit = defineEmits<{ submit: [text: string]; cancel: [] }>()
const text = defineModel<string>({ default: '' })
const field = ref<HTMLTextAreaElement | null>(null)
const mod = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'

function submit(): void {
  const value = text.value.trim()
  if (value && !props.busy && value.length <= props.max) emit('submit', value)
}

function onKey(event: KeyboardEvent): void {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault()
    submit()
  } else if (event.key === 'Escape') {
    event.stopPropagation()
    emit('cancel')
  }
}

onMounted(() => {
  if (props.autofocus) void nextTick(() => field.value?.focus())
})
defineExpose({ focus: () => field.value?.focus() })
</script>

<template>
  <form class="editor" @submit.prevent="submit">
    <textarea
      ref="field"
      v-model="text"
      class="field"
      :rows="rows"
      :aria-label="label"
      :placeholder="placeholder"
      :maxlength="max"
      @keydown="onKey"
    />
    <div class="row">
      <span class="hint" aria-hidden="true"><kbd>{{ mod }}</kbd><kbd>Enter</kbd></span>
      <slot name="extra" />
      <PButton v-if="cancel || text" size="sm" variant="ghost" @click="emit('cancel')">{{ cancel ? 'Cancel' : 'Clear' }}</PButton>
      <PButton size="sm" variant="primary" type="submit" :icon="icon" :loading="busy" :disabled="!text.trim()">{{ verb }}</PButton>
    </div>
  </form>
</template>

<style scoped>
/* One sheet: the words on top, the keys and the verb along its foot. */
.editor {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--pn-border-strong);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  box-shadow: var(--pn-shadow-control);
  transition: border-color var(--pn-dur-1) var(--pn-ease);
}

/* Your words: the sheet takes an ink edge while you write. */
.editor:focus-within {
  border-color: var(--pn-ink);
  outline: 2px solid color-mix(in oklch, var(--pn-ink) 24%, transparent);
  outline-offset: 0;
}

.field {
  width: 100%;
  min-height: 0;
  max-height: 40vh;
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-1);
  border: 0;
  outline: 0;
  background: none;
  color: var(--pn-text);
  resize: none;
  field-sizing: content;
  font: 400 var(--pn-text-md) / 1.5 var(--pn-font);
}

.field::placeholder {
  color: var(--pn-text-faint);
}

.row {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-1);
  padding: var(--pn-space-1) var(--pn-space-2) var(--pn-space-2) var(--pn-space-3);
}

.hint {
  display: inline-flex;
  gap: 3px;
  margin-right: auto;
}

@media (pointer: coarse) {
  .hint {
    visibility: hidden;
  }
}
</style>
