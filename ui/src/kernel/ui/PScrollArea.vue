<script setup lang="ts">
// Custom calm scroll container backed by reka-ui ScrollArea.
import { ScrollAreaRoot, ScrollAreaScrollbar, ScrollAreaThumb, ScrollAreaViewport } from 'reka-ui'

withDefaults(
  defineProps<{
    orientation?: 'vertical' | 'horizontal' | 'both'
    maxHeight?: string
  }>(),
  { orientation: 'vertical', maxHeight: undefined },
)
</script>

<template>
  <ScrollAreaRoot class="pn-scroll-area" :style="maxHeight ? { maxHeight } : undefined">
    <ScrollAreaViewport class="viewport">
      <slot />
    </ScrollAreaViewport>
    <ScrollAreaScrollbar
      v-if="orientation === 'vertical' || orientation === 'both'"
      orientation="vertical"
      class="bar vertical"
    >
      <ScrollAreaThumb class="thumb" />
    </ScrollAreaScrollbar>
    <ScrollAreaScrollbar
      v-if="orientation === 'horizontal' || orientation === 'both'"
      orientation="horizontal"
      class="bar horizontal"
    >
      <ScrollAreaThumb class="thumb" />
    </ScrollAreaScrollbar>
  </ScrollAreaRoot>
</template>

<style scoped>
.pn-scroll-area {
  position: relative;
  overflow: hidden;
  min-height: 0;
  width: 100%;
  height: 100%;
}

.viewport {
  width: 100%;
  height: 100%;
}

.bar {
  display: flex;
  user-select: none;
  touch-action: none;
  background: transparent;
  padding: 1px;
}

.bar.vertical {
  width: 8px;
}

.bar.horizontal {
  flex-direction: column;
  height: 8px;
}

.thumb {
  flex: 1;
  background: var(--pn-border-strong);
}
</style>
