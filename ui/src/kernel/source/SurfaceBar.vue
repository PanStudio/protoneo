<script setup lang="ts">
// The strip above the document: contents toggle on narrower layouts, zoom for
// PDFs, the embedder's tools and the layer menu. Until the source says what it
// is the capsule keeps its line unseen: a PDF's zoom and place would otherwise
// widen it under the reader's eye.
import PButton from '../ui/PButton.vue'
import LayerMenu from './LayerMenu.vue'
import type { SourceLayer } from './layers'
import type { PdfZoom } from './pdfZoom'

defineProps<{ layers: readonly SourceLayer[]; zoom: PdfZoom | null; navToggle: boolean; navOpen: boolean; settled?: boolean }>()
const emit = defineEmits<{ 'toggle-layer': [id: string]; 'toggle-nav': [] }>()
</script>

<template>
  <header class="bar">
    <div :class="['capsule', { held: settled === false }]">
    <PButton v-if="navToggle" icon="menu" label="Contents" title="Contents" :aria-expanded="navOpen" @click="emit('toggle-nav')"><span class="word">Contents</span></PButton>
    <span v-if="zoom" class="zoom">
      <PButton label="Zoom out" @click="zoom.step(-0.25)">−</PButton>
      <span class="pct pn-num">{{ zoom.known.value ? `${Math.round(zoom.scale.value * 100)}%` : '' }}</span>
      <PButton label="Zoom in" @click="zoom.step(0.25)">+</PButton>
      <PButton v-if="!zoom.fitted.value" @click="zoom.fit()">Fit</PButton>
    </span>
    <span v-if="$slots.default" class="tools"><slot /></span>
    <LayerMenu v-if="layers.length" class="layers" :layers="layers" @toggle-layer="emit('toggle-layer', $event)" />
    </div>
    <div v-if="$slots.note" class="slip"><slot name="note" /></div>
  </header>
</template>

<style scoped>
/* The instruments lie on the desk above the page as one capsule, not a strip
   bolted across the pane. */
.bar {
  --pn-control-height: calc(30px * var(--pn-scale) * var(--pn-density));
  position: relative;
  z-index: 10;
  display: flex;
  justify-content: center;
  padding: 10px var(--pn-space-3) 2px;
  background: var(--pn-well);
}

.capsule {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  max-width: 100%;
  padding: 5px;
  border-radius: calc(var(--pn-radius) + 5px);
  background: var(--pn-surface-raised);
  box-shadow: var(--pn-shadow-sheet);
}

.held {
  visibility: hidden;
}
/* A word about the page hangs under the capsule, over the page's top, so it
   comes and goes without moving the pages. */
.slip {
  position: absolute;
  top: calc(100% + var(--pn-space-2));
  left: 50%;
  width: max-content;
  max-width: min(560px, calc(100% - 2 * var(--pn-space-4)));
  transform: translateX(-50%);
}

.capsule :deep(.pn-btn) {
  box-shadow: none;
}

.capsule :deep(.search) {
  flex: 1 1 150px;
  width: auto;
  min-width: 110px;
}

.capsule :deep(.pn-input) {
  min-height: var(--pn-control-height);
  padding-block: 3px;
  border-color: var(--pn-border);
  background: var(--pn-bg);
  font-size: var(--pn-text-sm);
}

/* Zoom reads as one control: two quiet steps around the figure. */
.zoom {
  padding: 0 2px;
  border-right: 1px solid var(--pn-border);
}

.zoom :deep(.pn-btn) {
  height: calc(var(--pn-control-height) - 6px);
  padding: 0 8px;
  border-color: transparent;
  box-shadow: none;
  background: none;
  color: var(--pn-text-muted);
}

.zoom :deep(.pn-btn:hover:not(:disabled)) {
  background: var(--pn-surface-muted);
  color: var(--pn-text);
}

.zoom,
.tools {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-1);
}

.tools {
  min-width: 0;
  justify-content: flex-end;
  gap: var(--pn-space-2);
  margin-left: auto;
}

.layers {
  margin-left: auto;
}

.tools + .layers {
  margin-left: 0;
}

.pct {
  min-width: 4.5ch;
  text-align: center;
  font-family: var(--pn-font-mono);
  font-size: 12px;
  color: var(--pn-text-muted);
}

/* A narrow page column keeps the search readable; the contents toggle keeps its icon. */
@container doc (max-width: 840px) {
  .word {
    display: none;
  }
}

/* On a phone the bar runs edge to edge as one row: zoom steps, the tools, the
   layer menu. The zoom figure gives way; Fit says when the page is off fit. */
@container surface (max-width: 639px) {
  .bar {
    padding: 0;
  }

  .capsule {
    width: 100%;
    gap: var(--pn-space-1);
    border-radius: 0;
    box-shadow: 0 1px 0 var(--pn-border);
  }

  .zoom {
    flex: none;
    gap: 0;
    padding: 0;
  }

  .zoom :deep(.pn-btn) {
    padding: 0 7px;
  }

  .pct {
    display: none;
  }

  .tools {
    flex: 1 1 auto;
    margin-left: 0;
    gap: var(--pn-space-1);
  }

  .capsule :deep(.search) {
    flex: 1 1 auto;
    min-width: 0;
  }
}
</style>
