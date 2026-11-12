<script setup lang="ts">
// One source on its own: the source surface with one built-in layer that marks
// the document's figures, tables and equations, and a search over its spans.
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useSourceStore } from '../stores/source'
import PPage from '../ui/PPage.vue'
import { rememberedLayers, saveLayers, type SourceLayer, type SpanMark } from './layers'
import SourceSearch from './SourceSearch.vue'
import SourceSurface from './SourceSurface.vue'

import PStatus from '../ui/PStatus.vue'

const LAYER_KEY = 'protoneo.source.layers'

const props = defineProps<{ sourceId: string; focusSpanId: string | null }>()
const router = useRouter()
const store = computed(() => useSourceStore(props.sourceId))
const focus = ref<string | null>(props.focusSpanId)
const surface = ref<InstanceType<typeof SourceSurface> | null>(null)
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

function openHit(spanId: string): void {
  focus.value = spanId
  surface.value?.reveal(spanId)
  void router.replace({ query: { span: spanId } })
}

watch(() => props.focusSpanId, (s) => (focus.value = s))
</script>

<template>
  <PPage class="source-page" :crumbs="[{ label: 'Sources', to: '/sources' }]" flush wide compact>
    <template #title><h1 class="name">{{ store.source?.title ?? 'Source' }}</h1></template>
    <template #meta>
      <PStatus
        v-if="store.source"
        :status="store.source.status"
        :label="store.source.status === 'failed' ? `Stopped: ${store.source.error || 'parse failed'}` : undefined"
      />
      <span v-if="store.source" class="pn-num">{{ store.spans.length }} spans</span>
      <span class="pn-faint id">{{ sourceId }}</span>
    </template>
    <SourceSurface
      ref="surface"
      :source-id="sourceId"
      :layers="layers"
      :marks="marks"
      :focus-span-id="focus"
      storage-key="protoneo.source"
      @toggle-layer="toggle"
    >
      <template #toolbar><SourceSearch :source-id="sourceId" :active-span-id="focus" @open="openHit" /></template>
    </SourceSurface>
  </PPage>
</template>

<style scoped>
.source-page {
  flex: none;
  height: 100dvh;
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
