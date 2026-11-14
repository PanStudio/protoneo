<script setup lang="ts">
// The work on the left and the paper on the right, each side scrolling on its
// own. The shell's .pn-split grid rule shares PSplit's class and holds the panes
// at their content's height, and the splitter clips them, so neither side would
// scroll; here the panes stretch to the split and a box inside each scrolls.
import PSplit from '../../../kernel/ui/PSplit.vue'

defineProps<{ storageKey: string; initial: number }>()
</script>

<template>
  <PSplit class="paper-split" :storage-key="storageKey" :initial="initial">
    <template #left>
      <div class="side"><slot name="left" /></div>
    </template>
    <template #right>
      <div class="side"><slot name="right" /></div>
    </template>
  </PSplit>
</template>

<style scoped>
.paper-split.pn-split {
  align-items: stretch;
  gap: 0;
}

/* Stacked or split, a side holds its content's margins, so a placeholder's
   margin cannot push the side down and let it jump when the content lands. */
.side {
  display: flow-root;
}

/* Stacked, the paper covers the page when called, so its pane holds nothing in
   the flow and draws no rule under the work. */
.paper-split.pn-split-stack :deep(> .right) {
  border-top: 0;
}

.pn-split .side {
  height: 100%;
  overflow: auto;
  overscroll-behavior: contain;
}
</style>
