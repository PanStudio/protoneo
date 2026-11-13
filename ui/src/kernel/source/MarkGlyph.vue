<script setup lang="ts">
// A mark's shape, on the ArgumentMap vocabulary: shape says the kind, hollow a
// quote that failed the check, faded a withdrawn event. A tick is hatched like
// every machine-made thing; hollow, it is a quote not checked yet.
import type { SpanMark } from './layers'

defineProps<{ mark: SpanMark }>()

const SHAPES: Record<SpanMark['shape'], string> = {
  claim: 'M-5.5 0a5.5 5.5 0 1 0 11 0a5.5 5.5 0 1 0-11 0',
  question: 'M0 6.5L6.5-5.5H-6.5Z',
  challenge: 'M0-6.5L6.5 5.5H-6.5Z',
  answer: 'M-5.5-5.5h11v11h-11Z',
  concession: 'M0-6.5L6.5 0L0 6.5L-6.5 0Z',
  note: 'M-2.75-6.5h5.5v13h-5.5Z',
  // A framed picture: the one mark that reads as a thing on the page.
  object: 'M-6-5.5h12v11h-12ZM-6 2.5l3.5-3.5 3 3 2-2 3.5 3.5',
  finding: 'M-5 6.5V-6.5H5.5L2.5-2.5 5.5 1.5H-5',
  entity: 'M0-6.5L5.6-3.25V3.25L0 6.5L-5.6 3.25V-3.25Z',
  tick: 'M-6.5-2.5h13v5h-13Z',
  diamond: 'M0-6L6 0L0 6L-6 0Z',
  square: 'M-5-5h10v10h-10Z',
  memo: 'M-5-6.5h6.5l3.5 3.5v9.5h-10ZM1.5-6.5v3.5h3.5M-2.5 0.5h5M-2.5 3.5h5',
}
const HATCH = 'M-4.5 2.5l3-5M-0.5 2.5l3-5M3.5 2.5l2.4-4'
</script>

<template>
  <svg
    class="glyph"
    :class="{ hollow: mark.hollow, faded: mark.faded, fresh: mark.fresh, open: mark.shape === 'object' || mark.shape === 'tick' || mark.shape === 'memo' }"
    viewBox="-8 -8 16 16"
    width="14"
    height="14"
    aria-hidden="true"
    :style="{ color: mark.color }"
    :data-shape="mark.shape"
  >
    <path :d="SHAPES[mark.shape]" />
    <path v-if="mark.shape === 'tick' && !mark.hollow" :d="HATCH" class="hatch" />
  </svg>
</template>

<style scoped>
.glyph {
  display: block;
  flex: none;
}

path {
  fill: currentColor;
  stroke: currentColor;
  stroke-width: 1.5;
  stroke-linejoin: miter;
}

.hollow path,
.open path {
  fill: none;
}

.hatch {
  stroke-width: 1.25;
}

[data-shape='tick'] path:first-child {
  stroke-width: 1.25;
}

.hollow[data-shape='tick'] path {
  stroke-dasharray: 2 1.5;
}

.faded {
  opacity: 0.4;
}

.fresh {
  animation: mark-in 180ms var(--pn-ease) 1;
}

@keyframes mark-in {
  from {
    transform: scale(0.2);
    opacity: 0;
  }
}
</style>
