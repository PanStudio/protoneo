<script setup lang="ts">
// Floating popover backed by reka-ui.
import { PopoverContent, PopoverPortal, PopoverRoot, PopoverTrigger } from 'reka-ui'

withDefaults(
  defineProps<{
    align?: 'start' | 'center' | 'end'
    width?: string
  }>(),
  { align: 'end', width: '320px' },
)
const open = defineModel<boolean>('open', { default: false })
</script>

<template>
  <PopoverRoot v-model:open="open">
    <PopoverTrigger as-child>
      <slot name="trigger" />
    </PopoverTrigger>
    <PopoverPortal>
      <PopoverContent
        class="pn-popover"
        :style="{ '--pn-popover-width': width }"
        :align="align"
        :side-offset="6"
        :collision-padding="12"
      >
        <slot />
      </PopoverContent>
    </PopoverPortal>
  </PopoverRoot>
</template>

<style scoped>
:global(.pn-popover) {
  z-index: 70;
  width: min(var(--pn-popover-width, 320px), calc(100vw - 24px));
  padding: var(--pn-space-3);
  background: var(--pn-surface-raised);
  color: var(--pn-text);
  border: 0;
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-elevation-raised);
  outline: none;
}
</style>
