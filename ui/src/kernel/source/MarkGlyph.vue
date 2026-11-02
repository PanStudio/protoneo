<script setup lang="ts">
// A mark's shape, on the ArgumentMap vocabulary: shape says the kind, hollow a
// quote that failed the check, faded a withdrawn event.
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
}
</script>

<template>
  <svg
    class="glyph"
    :class="{ hollow: mark.hollow, faded: mark.faded, fresh: mark.fresh, open: mark.shape === 'object' }"
    viewBox="-8 -8 16 16"
    width="14"
    height="14"
    aria-hidden="true"
    :style="{ color: mark.color }"
    :data-shape="mark.shape"
  >
    <path :d="SHAPES[mark.shape]" />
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
