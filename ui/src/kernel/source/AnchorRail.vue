<script setup lang="ts">
// Citations pointing into this source, in document order. Anchors whose span
// is not in the source are listed last and flagged.
import { computed } from 'vue'
import type { Anchor, Span } from './adapters'
import { anchorIndex } from './highlight'

const props = defineProps<{ anchors: readonly Anchor[]; spans: readonly Span[]; focusSpanId: string | null }>()
const emit = defineEmits<{ 'anchor-click': [anchor: Anchor] }>()

const ordered = computed(() => {
  const seq = new Map(props.spans.map((s) => [s.spanId, s.seq]))
  const { unresolved } = anchorIndex(props.spans, props.anchors)
  const resolved = props.anchors.filter((a) => seq.has(a.span_id)).sort((a, b) => seq.get(a.span_id)! - seq.get(b.span_id)!)
  return { resolved, unresolved }
})

function tone(status: string): string {
  if (status === 'verified') return 'ok'
  if (status === 'unverified' || status === 'missing_span') return 'danger'
  return ''
}
</script>

<template>
  <aside class="rail" aria-label="Citations">
    <h2>Citations <span class="count">{{ anchors.length }}</span></h2>
    <p v-if="anchors.length === 0" class="empty">No citations point into this source.</p>
    <ul>
      <li v-for="a in ordered.resolved" :key="a.id">
        <button type="button" class="anchor" :class="{ active: a.span_id === focusSpanId }" :data-tone="tone(a.status)" @click="emit('anchor-click', a)">
          <span class="label">{{ a.label }}</span>
          <span v-if="a.quote" class="quote">"{{ a.quote }}"</span>
          <span v-if="a.status && a.status !== 'verified'" class="status">{{ a.status.replace(/_/g, ' ') }}</span>
        </button>
      </li>
      <li v-for="a in ordered.unresolved" :key="a.id">
        <div class="anchor" data-tone="danger">
          <span class="label">{{ a.label }}</span>
          <span v-if="a.quote" class="quote">"{{ a.quote }}"</span>
          <span class="status">span {{ a.span_id }} is not in this source</span>
        </div>
      </li>
    </ul>
  </aside>
</template>

<style scoped>
.rail {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  min-width: 0;
}

h2 {
  font-size: 14px;
}

.count {
  font-weight: 400;
  color: var(--pn-text-faint);
}

.empty {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: 13px;
}

ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.anchor {
  font: inherit;
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 2px;
  text-align: left;
  padding: var(--pn-space-2);
  background: var(--pn-surface);
  border: 1px solid var(--pn-border);
  border-left: 3px solid var(--pn-border-strong);
  border-radius: var(--pn-radius);
  cursor: pointer;
  font-size: 13px;
}

.anchor[data-tone='ok'] {
  border-left-color: var(--pn-ok);
}

.anchor[data-tone='danger'] {
  border-left-color: var(--pn-danger);
}

.anchor.active {
  background: var(--pn-accent-soft);
}

.label {
  font-weight: 600;
}

.quote {
  color: var(--pn-text-muted);
}

.status {
  font-size: var(--pn-text-xs);
  color: var(--pn-danger);
}
</style>
