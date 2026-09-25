<script setup lang="ts">
// Parsed Markdown shown as text, split on span char ranges so every span is
// clickable and anchored spans are highlighted.
import { computed } from 'vue'
import type { Span } from './adapters'
import { textSegments, type Mark } from './highlight'

const props = defineProps<{ text: string; spans: readonly Span[]; marks: ReadonlyMap<string, Mark> }>()
const emit = defineEmits<{ 'span-click': [spanId: string] }>()

const segments = computed(() => textSegments(props.text, props.spans, props.marks))
</script>

<template>
  <div class="md">
    <template v-for="seg in segments" :key="seg.start">
      <span
        v-if="seg.spanId"
        class="span"
        :class="{ marked: seg.mark, focused: seg.mark?.focused }"
        :data-span-id="seg.spanId"
        :data-status="seg.mark?.status ?? ''"
        @click="emit('span-click', seg.spanId)"
        >{{ seg.text }}</span
      ><template v-else>{{ seg.text }}</template>
    </template>
  </div>
</template>

<style scoped>
.md {
  white-space: pre-wrap;
  word-break: break-word;
  font-family: var(--pn-font-read);
  font-size: var(--pn-read-size);
  line-height: var(--pn-read-lead);
  max-width: calc(var(--pn-reading-measure) + 2 * var(--pn-space-4));
  padding: var(--pn-space-4);
  background: var(--pn-surface);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
}

.span {
  cursor: pointer;
  border-radius: 2px;
}

.span:hover {
  background: var(--pn-surface-muted);
}

.span.marked {
  background: var(--pn-accent-soft);
  box-shadow: inset 0 -2px 0 var(--pn-accent);
}

.span.marked[data-status='unverified'],
.span.marked[data-status='missing_span'] {
  background: var(--pn-danger-soft);
  box-shadow: inset 0 -2px 0 var(--pn-danger);
}

.span.focused {
  background: var(--pn-hl-on);
}
</style>
