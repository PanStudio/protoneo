<script setup lang="ts">
// How well the paper holds a claim up, in pencil since it is a machine's
// reading: solid where results stand behind it, hatched where they are thin,
// a dashed outline where none were found. Always beside the word.
import type { Support } from './claimsMap'

defineProps<{ support: Support }>()
</script>

<template>
  <span :class="['glyph', support]" aria-hidden="true" />
</template>

<style scoped>
.glyph {
  display: inline-block;
  flex: none;
  width: 10px;
  height: 10px;
  border: 1.5px solid var(--pn-graphite);
  border-radius: 2px;
}

.held {
  background: var(--pn-graphite);
}

.thin {
  background: var(--pn-hatch-fine);
}

.open {
  border-style: dashed;
}
</style>
