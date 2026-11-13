<script setup lang="ts">
// One source on its own, in the reading room: one built-in layer marks the
// document's figures, tables and equations, beside the reader's own notes.
// Opened from a run, the room can send a note to that run's panel.
import { computed, ref } from 'vue'
import ReadingRoom from '../reading/ReadingRoom.vue'
import { useSourceStore } from '../stores/source'
import PPage from '../ui/PPage.vue'
import PStatus from '../ui/PStatus.vue'
import { rememberedLayers, saveLayers, type SourceLayer, type SpanMark } from './layers'

const LAYER_KEY = 'protoneo.source.layers'

const props = defineProps<{ sourceId: string; focusSpanId: string | null; runId?: string | null }>()
const store = computed(() => useSourceStore(props.sourceId))
const objectsOn = ref(rememberedLayers(LAYER_KEY, [{ id: 'objects', label: 'Objects', on: true, count: 0 }]))

const marks = computed<SpanMark[]>(() =>
  store.value.structure.objects.flatMap((o) => {
    const spanId = o.span_id ?? o.caption_span_id
    if (!spanId) return []
    return [{ id: `object:${spanId}`, spanId, layer: 'objects', shape: 'object' as const, color: 'var(--pn-accent)', tint: 'accent' as const, label: o.caption ? `${o.label}: ${o.caption}` : o.label }]
  }),
)
const layers = computed<SourceLayer[]>(() => objectsOn.value.map((l) => ({ ...l, count: marks.value.length })))

function toggle(id: string): void {
  objectsOn.value = objectsOn.value.map((l) => (l.id === id ? { ...l, on: !l.on } : l))
  saveLayers(LAYER_KEY, objectsOn.value)
}
</script>

<template>
  <PPage class="source-page" :crumbs="[{ label: 'Sources', to: '/sources' }]" flush wide compact>
    <template #title><h1 class="name pn-source-title">{{ store.source?.title ?? 'Source' }}</h1></template>
    <template #meta>
      <PStatus
        v-if="store.source"
        :status="store.source.status"
        :label="store.source.status === 'failed' ? `Stopped: ${store.source.error || 'parse failed'}` : undefined"
      />
      <span v-if="store.source" class="pn-num">{{ store.spans.length }} spans</span>
      <span class="pn-faint id">{{ sourceId }}</span>
      <RouterLink v-if="runId" class="from-run" :to="{ name: 'run', params: { runId } }" title="Notes can be sent to this run's panel">
        from run <span class="pn-mono">{{ runId }}</span>
      </RouterLink>
    </template>
    <ReadingRoom
      :source-id="sourceId"
      :run-id="runId"
      :layers="layers"
      :marks="marks"
      :focus-span-id="focusSpanId"
      storage-key="protoneo.source"
      @toggle-layer="toggle"
    />
  </PPage>
</template>

<style scoped>
.source-page {
  flex: none;
  height: calc(100dvh - 2 * var(--pn-shell-gap));
  overflow: hidden;
  border-radius: var(--pn-radius-md);
}

.source-page :deep(.head) {
  padding-block: var(--pn-space-3);
}

.name {
  font-size: var(--pn-text-lg);
  letter-spacing: -0.02em;
  overflow-wrap: anywhere;
}

.id {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
}

.from-run {
  color: var(--pn-own-panel);
  font-size: var(--pn-text-xs);
  text-decoration: none;
}

.from-run:hover {
  text-decoration: underline;
}

@media (max-width: 900px) {
  .source-page {
    height: calc(100dvh - 56px);
  }
}

/* A phone keeps its height for the document. */
@media (max-width: 700px) {
  .source-page :deep(.head) {
    padding-block: var(--pn-space-2);
    gap: var(--pn-space-1);
  }

  .name {
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    font-size: var(--pn-text-md);
  }

  .id {
    display: none;
  }
}
</style>
