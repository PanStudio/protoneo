<script setup lang="ts">
// The strip above the document: contents toggle on narrower layouts, zoom for
// PDFs, the embedder's tools and the layer menu.
import PButton from '../ui/PButton.vue'
import LayerMenu from './LayerMenu.vue'
import type { SourceLayer } from './layers'
import type { PdfZoom } from './pdfZoom'

defineProps<{ layers: readonly SourceLayer[]; zoom: PdfZoom | null; navToggle: boolean; navOpen: boolean }>()
const emit = defineEmits<{ 'toggle-layer': [id: string]; 'toggle-nav': [] }>()
</script>

<template>
  <header class="bar">
    <div class="capsule">
    <PButton v-if="navToggle" icon="menu" :aria-expanded="navOpen" @click="emit('toggle-nav')">Contents</PButton>
    <span v-if="zoom" class="zoom">
      <PButton label="Zoom out" @click="zoom.step(-0.25)">−</PButton>
      <span class="pct pn-num">{{ Math.round(zoom.scale.value * 100) }}%</span>
      <PButton label="Zoom in" @click="zoom.step(0.25)">+</PButton>
      <PButton v-if="!zoom.fitted.value" @click="zoom.fit()">Fit</PButton>
    </span>
    <span v-if="$slots.default" class="tools"><slot /></span>
    <LayerMenu v-if="layers.length" class="layers" :layers="layers" @toggle-layer="emit('toggle-layer', $event)" />
    </div>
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

/* On a phone the zoom and layer controls share a row; the tools take the next. */
@container surface (max-width: 639px) {
  .bar {
    padding: 0;
  }

  .capsule {
    flex-wrap: wrap;
    width: 100%;
    border-radius: 0;
    box-shadow: 0 1px 0 var(--pn-border);
  }

  .tools {
    order: 1;
    flex: 1 1 100%;
    margin-left: 0;
  }

  .tools :deep(> *) {
    width: 100%;
  }

  .tools + .layers {
    margin-left: auto;
  }
}
</style>
