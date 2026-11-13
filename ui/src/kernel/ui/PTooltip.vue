<script setup lang="ts">
// Accessible tooltip backed by reka-ui.
import { TooltipContent, TooltipPortal, TooltipProvider, TooltipRoot, TooltipTrigger } from 'reka-ui'

withDefaults(
  defineProps<{
    content: string
    side?: 'top' | 'right' | 'bottom' | 'left'
    delay?: number
  }>(),
  { side: 'top', delay: 250 },
)
</script>

<template>
  <TooltipProvider :delay-duration="delay">
    <TooltipRoot>
      <TooltipTrigger as-child>
        <slot />
      </TooltipTrigger>
      <TooltipPortal>
        <TooltipContent class="pn-tooltip" :side="side" :side-offset="6">
          {{ content }}
        </TooltipContent>
      </TooltipPortal>
    </TooltipRoot>
  </TooltipProvider>
</template>

<style scoped>
:global(.pn-tooltip) {
  z-index: 90;
  max-width: 320px;
  padding: var(--pn-space-1) var(--pn-space-2);
  border: 1px solid var(--pn-border-strong);
  background: var(--pn-surface-raised);
  color: var(--pn-text);
  box-shadow: var(--pn-elevation-raised);
  font: 400 var(--pn-text-xs) / 1.4 var(--pn-font);
}
</style>
