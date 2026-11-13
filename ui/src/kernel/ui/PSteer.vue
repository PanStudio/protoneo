<script setup lang="ts">
// Steering (spec 09, human controls): where you ask or instruct a machine. It
// sits on your ground with an ink rule, names who will answer, and sends on
// Ctrl or Cmd + Enter. While a machine answers, Send becomes Stop and Escape
// stops it. A soft limit counts down near the end and holds Send when over.
import { computed, ref, useId } from 'vue'
import PButton from './PButton.vue'

const props = withDefaults(
  defineProps<{
    modelValue: string
    /** Visible label: "Ask the source", "Instruct the panel". */
    label: string
    placeholder?: string
    targets?: readonly { value: string; label: string }[]
    target?: string | null
    busy?: boolean
    disabled?: boolean
    sendLabel?: string
    rows?: number
    /** Send is a secondary button, when the surface already has a primary. */
    quiet?: boolean
    /** Soft character limit: typing past it is allowed, sending is not. */
    limit?: number
    /** Ids of elements that describe the field, such as a caller's error. */
    describedby?: string
  }>(),
  { placeholder: '', targets: () => [], target: null, sendLabel: 'Send', rows: 3 },
)
const emit = defineEmits<{ 'update:modelValue': [value: string]; 'update:target': [value: string]; send: []; stop: [] }>()
const id = useId()
const field = ref<HTMLTextAreaElement | null>(null)
const left = computed(() => (props.limit ? props.limit - props.modelValue.length : null))
const over = computed(() => left.value !== null && left.value < 0)
const counting = computed(() => left.value !== null && props.limit !== undefined && left.value <= Math.max(20, props.limit * 0.1))
const described = computed(() => [counting.value ? `${id}-count` : '', props.describedby ?? ''].filter(Boolean).join(' ') || undefined)
const ready = computed(() => props.modelValue.trim().length > 0 && !props.disabled && !over.value)
const mod = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'

function key(event: KeyboardEvent): void {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
    event.preventDefault()
    if (ready.value && !props.busy) emit('send')
  } else if (event.key === 'Escape' && props.busy) {
    event.preventDefault()
    event.stopPropagation()
    emit('stop')
  }
}
defineExpose({ focus: () => field.value?.focus() })
</script>

<template>
  <div :class="['pn-steer', 'pn-yours', { busy, disabled }]">
    <label :for="id" class="label"><span class="pn-sign pn-sign--ink" aria-hidden="true" />{{ label }}</label>
    <textarea
      :id="id"
      ref="field"
      class="field"
      :rows="rows"
      :value="modelValue"
      :placeholder="placeholder"
      :disabled="disabled"
      :aria-invalid="over || undefined"
      :aria-describedby="described"
      @input="emit('update:modelValue', ($event.target as HTMLTextAreaElement).value)"
      @keydown="key"
    />
    <div class="row">
      <label v-if="targets.length" class="to">
        <span>To</span>
        <select :value="target ?? targets[0]?.value" :disabled="disabled || busy" @change="emit('update:target', ($event.target as HTMLSelectElement).value)">
          <option v-for="t in targets" :key="t.value" :value="t.value">{{ t.label }}</option>
        </select>
      </label>
      <slot name="extra" />
      <span v-if="counting" :id="`${id}-count`" :class="['count', { over }]">{{ over ? `${-left!} over the limit` : `${left} left` }}</span>
      <span class="hint" aria-hidden="true">{{ busy ? 'Esc' : `${mod} ↵` }}</span>
      <PButton v-if="busy" size="sm" icon="stop" @click="emit('stop')">Stop</PButton>
      <PButton v-else size="sm" :variant="quiet ? 'secondary' : 'primary'" icon="send" :disabled="!ready" @click="emit('send')">{{ sendLabel }}</PButton>
    </div>
  </div>
</template>

<style scoped>
.pn-steer {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-2);
  box-shadow:
    inset 0 0 0 1px var(--pn-ink-line),
    var(--pn-shadow-control);
  transition: box-shadow var(--pn-dur-1) var(--pn-ease);
}

.pn-steer:focus-within {
  box-shadow:
    inset 0 0 0 2px var(--pn-ink),
    0 0 0 4px var(--pn-ink-soft);
}

.disabled {
  opacity: 0.6;
}

.label {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  color: var(--pn-ink);
}

.field {
  width: 100%;
  min-height: 3lh;
  padding: 0;
  border: 0;
  background: none;
  resize: vertical;
  font: inherit;
  font-size: var(--pn-text-read);
  line-height: 1.5;
  color: var(--pn-text);
  outline: none;
}

.field::placeholder {
  color: var(--pn-text-faint);
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-2);
}

.to {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-right: auto;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.to select {
  max-width: 28ch;
  min-height: 28px;
  padding: 0 6px;
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  font: inherit;
  color: var(--pn-text);
}

.count {
  font-family: var(--pn-font-mono);
  font-size: 11.5px;
  color: var(--pn-text-muted);
  font-variant-numeric: tabular-nums;
}

.count.over {
  color: var(--pn-danger);
  font-weight: 600;
}

.hint {
  font-family: var(--pn-font-mono);
  font-size: 11.5px;
  color: var(--pn-text-faint);
}
</style>
