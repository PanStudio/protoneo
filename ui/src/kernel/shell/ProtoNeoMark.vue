<script setup lang="ts">
// The ProtoNeo mark (spec 09): an N whose first stem is the panel's draft,
// hatched in graphite, and whose stroke and second stem are yours, in ink.
import { useId } from 'vue'

const hatch = `pn-mark-hatch-${useId()}`
</script>

<template>
  <svg class="protoneo-mark" viewBox="0 0 32 32" aria-hidden="true" focusable="false">
    <defs>
      <pattern :id="hatch" width="2.6" height="2.6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect class="draft" width="1.15" height="2.6" />
      </pattern>
    </defs>
    <rect x="5" y="5" width="6" height="22" :fill="`url(#${hatch})`" />
    <path class="ink" d="M5 5H11L21 18.75V5H27V27H21Z" />
  </svg>
</template>

<style scoped>
.protoneo-mark {
  display: inline-block;
  flex: none;
  width: var(--pn-mark-size, 28px);
  height: var(--pn-mark-size, 28px);
}

.draft {
  fill: var(--pn-graphite);
}

.ink {
  fill: var(--pn-ink);
}
</style>
