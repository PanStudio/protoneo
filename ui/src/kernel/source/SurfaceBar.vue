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
    <PButton v-if="navToggle" icon="menu" :aria-expanded="navOpen" @click="emit('toggle-nav')">Contents</PButton>
    <span v-if="zoom" class="zoom">
      <PButton label="Zoom out" @click="zoom.step(-0.25)">−</PButton>
      <span class="pct pn-num">{{ Math.round(zoom.scale.value * 100) }}%</span>
      <PButton label="Zoom in" @click="zoom.step(0.25)">+</PButton>
      <PButton v-if="!zoom.fitted.value" @click="zoom.fit()">Fit</PButton>
    </span>
    <span v-if="$slots.default" class="tools"><slot /></span>
    <LayerMenu v-if="layers.length" class="layers" :layers="layers" @toggle-layer="emit('toggle-layer', $event)" />
  </header>
</template>

<style scoped>
.bar {
  position: relative;
  z-index: 10;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

.zoom,
.tools {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-1);
}

.tools {
  flex-wrap: wrap;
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
  min-width: 4ch;
  text-align: center;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

/* On a phone the zoom and layer controls share a row; the tools take the next. */
@container surface (max-width: 639px) {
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
