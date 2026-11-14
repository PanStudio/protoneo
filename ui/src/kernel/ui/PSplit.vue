<script setup lang="ts">
// Two panes side by side backed by reka-ui Splitter; stacks below 960 px.
// Each pane scrolls on its own: Splitter pins `overflow: hidden` inline on a
// panel, so the scroll lives on an inner sheet. The root is `pn-panes`; it also
// carries `pn-split`, the class the desk's PaperSplit styles its sides against
// (a side that owns its scroll fills the sheet). The page grid in layout.css
// shares that name, so `pn-panes` holds its own display and gap over it. On
// paper the left pane prints alone and whole: the right is the reference you
// read beside it.
import { useMediaQuery } from '@vueuse/core'
import { SplitterGroup, SplitterPanel, SplitterResizeHandle } from 'reka-ui'
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{ initial?: number; min?: number; max?: number; storageKey?: string }>(),
  {
    initial: 540,
    min: 320,
    max: 900,
    storageKey: undefined,
  },
)

const stacked = useMediaQuery('(max-width: 960px)')
const rightDefaultPct = computed(() => Math.min(60, Math.max(20, Math.round((props.initial / 1440) * 100))))
const rightMinPct = computed(() => Math.min(45, Math.max(15, Math.round((props.min / 1440) * 100))))
const rightMaxPct = computed(() => Math.min(75, Math.max(30, Math.round((props.max / 1440) * 100))))
const autoSaveId = computed(() => (props.storageKey ? `protoneo.split.${props.storageKey}` : undefined))
</script>

<template>
  <div v-if="stacked" class="pn-split-stack">
    <div class="pane left"><slot name="left" /></div>
    <div class="pane right"><slot name="right" /></div>
  </div>
  <SplitterGroup v-else direction="horizontal" :auto-save-id="autoSaveId" class="pn-panes pn-split">
    <SplitterPanel :default-size="100 - rightDefaultPct" :min-size="100 - rightMaxPct" class="pane left">
      <div class="scroll"><slot name="left" /></div>
    </SplitterPanel>
    <SplitterResizeHandle class="handle" aria-label="Resize panes" />
    <SplitterPanel :default-size="rightDefaultPct" :min-size="rightMinPct" :max-size="rightMaxPct" class="pane right">
      <div class="scroll"><slot name="right" /></div>
    </SplitterPanel>
  </SplitterGroup>
</template>

<style scoped>
.pn-panes {
  display: flex;
  align-items: stretch;
  gap: 0;
  min-height: 0;
  height: 100%;
  width: 100%;
}

.pn-split-stack {
  display: flex;
  flex-direction: column;
  width: 100%;
}

.pane {
  min-width: 0;
  min-height: 0;
}

.scroll {
  height: 100%;
  overflow: auto;
  overscroll-behavior: contain;
}

.pn-split-stack .pane {
  overflow: visible;
}

.pn-split-stack .right {
  border-top: 1px solid var(--pn-border);
}

.handle {
  position: relative;
  flex: 0 0 1px;
  background: var(--pn-border);
  cursor: col-resize;
  outline: none;
}

.handle::after {
  content: '';
  position: absolute;
  inset: 0 -4px;
}

.handle::before {
  content: '';
  position: absolute;
  top: 50%;
  left: -2px;
  width: 5px;
  height: 36px;
  border-radius: 3px;
  background: var(--pn-border-strong);
  opacity: 0;
  transform: translateY(-50%);
  transition: opacity var(--pn-dur-1) var(--pn-ease);
}

.handle:hover::before,
.handle:focus-visible::before,
.handle[data-state='drag']::before {
  opacity: 1;
}

.handle:hover,
.handle[data-state='drag'] {
  background: var(--pn-border-strong);
}

/* From the keyboard the rule and its grip turn ink, the house focus. */
.handle:focus-visible {
  outline: none;
  background: var(--pn-ink);
}

.handle:focus-visible::before {
  background: var(--pn-ink);
  box-shadow: 0 0 0 2px var(--pn-bg);
}

@media print {
  .pn-panes {
    display: block !important;
    height: auto !important;
  }

  .pane.left {
    flex: none !important;
    overflow: visible !important;
  }

  .scroll {
    height: auto;
    overflow: visible;
  }

  .handle,
  .pane.right {
    display: none !important;
  }
}
</style>
