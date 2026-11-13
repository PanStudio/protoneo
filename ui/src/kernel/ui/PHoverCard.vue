<script setup lang="ts">
// Hover preview card backed by reka-ui. Emits `open` on first reveal for lazy data loading.
import { HoverCardContent, HoverCardPortal, HoverCardRoot, HoverCardTrigger } from 'reka-ui'
import { ref, watch } from 'vue'

withDefaults(
  defineProps<{
    openDelay?: number
    closeDelay?: number
    width?: string
    align?: 'start' | 'center' | 'end'
  }>(),
  { openDelay: 220, closeDelay: 120, width: '380px', align: 'start' },
)
const emit = defineEmits<{ open: [] }>()
const open = ref(false)

watch(open, (v) => {
  if (v) emit('open')
})
</script>

<template>
  <HoverCardRoot v-model:open="open" :open-delay="openDelay" :close-delay="closeDelay">
    <HoverCardTrigger as-child>
      <slot name="trigger" />
    </HoverCardTrigger>
    <HoverCardPortal>
      <HoverCardContent
        class="pn-hover-card"
        :style="{ '--pn-hover-width': width }"
        :align="align"
        :side-offset="6"
      >
        <slot />
      </HoverCardContent>
    </HoverCardPortal>
  </HoverCardRoot>
</template>

<style scoped>
:global(.pn-hover-card) {
  z-index: 75;
  width: min(var(--pn-hover-width, 380px), calc(100vw - 24px));
  padding: var(--pn-space-3);
  background: var(--pn-surface-raised);
  color: var(--pn-text);
  border: 0;
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-elevation-raised);
  outline: none;
}
</style>
