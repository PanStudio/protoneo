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
  }>(),
  { placeholder: '', busy: false, max: 20000, autofocus: false, rows: 4 },
)
const emit = defineEmits<{ submit: [text: string]; cancel: [] }>()
const text = defineModel<string>({ default: '' })
const field = ref<HTMLTextAreaElement | null>(null)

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
      class="pn-input field"
      :rows="rows"
      :aria-label="label"
      :placeholder="placeholder"
      :maxlength="max"
      @keydown="onKey"
    />
    <div class="row">
      <span class="hint pn-faint">Ctrl+Enter</span>
      <slot name="extra" />
      <PButton variant="ghost" @click="emit('cancel')">Cancel</PButton>
      <PButton variant="primary" type="submit" :loading="busy" :disabled="!text.trim()">{{ verb }}</PButton>
    </div>
  </form>
</template>

<style scoped>
.editor {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.field {
  width: 100%;
  min-height: 0;
  height: auto;
  padding: var(--pn-space-2);
  resize: vertical;
  font: 400 var(--pn-text-md) / 1.5 var(--pn-font);
}

.row {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-2);
}

.hint {
  margin-right: auto;
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
}
</style>
