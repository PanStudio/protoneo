<script setup lang="ts">
// Accessible single-value select backed by reka-ui.
import {
  SelectContent,
  SelectItem,
  SelectItemIndicator,
  SelectItemText,
  SelectPortal,
  SelectRoot,
  SelectTrigger,
  SelectValue,
  SelectViewport,
} from 'reka-ui'
import PIcon from './PIcon.vue'

export interface SelectOption {
  value: string
  label: string
  disabled?: boolean
}

withDefaults(
  defineProps<{
    options: readonly SelectOption[]
    placeholder?: string
    label?: string
    disabled?: boolean
  }>(),
  { placeholder: 'Choose…', label: undefined, disabled: false },
)
const model = defineModel<string>({ required: true })
</script>

<template>
  <SelectRoot v-model="model" :disabled="disabled">
    <SelectTrigger class="pn-input pn-select-trigger" :aria-label="label">
      <SelectValue :placeholder="placeholder" />
      <PIcon name="down" :size="14" />
    </SelectTrigger>
    <SelectPortal>
      <SelectContent class="pn-select-content" position="popper" :side-offset="4">
        <SelectViewport class="pn-select-viewport">
          <SelectItem
            v-for="opt in options"
            :key="opt.value"
            :value="opt.value"
            :disabled="opt.disabled"
            class="pn-select-item"
          >
            <SelectItemText>{{ opt.label }}</SelectItemText>
            <SelectItemIndicator class="ind"><PIcon name="check" :size="14" /></SelectItemIndicator>
          </SelectItem>
        </SelectViewport>
      </SelectContent>
    </SelectPortal>
  </SelectRoot>
</template>

<style scoped>
.pn-select-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
  cursor: pointer;
}

:global(.pn-select-content) {
  z-index: 85;
  min-width: var(--reka-select-trigger-width, 180px);
  max-height: 320px;
  background: var(--pn-surface-raised);
  color: var(--pn-text);
  border: 0;
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-elevation-raised);
}

:global(.pn-select-viewport) {
  padding: 4px;
}

:global(.pn-select-item) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
  min-height: var(--pn-control-height-sm);
  padding: 6px 10px;
  font: 400 var(--pn-text-sm) var(--pn-font);
  cursor: pointer;
  outline: none;
}

:global(.pn-select-item[data-highlighted]) {
  background: var(--pn-surface-muted);
}

:global(.pn-select-item[data-disabled]) {
  color: var(--pn-text-faint);
  cursor: not-allowed;
}
</style>
