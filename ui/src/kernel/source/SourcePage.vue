<script setup lang="ts">
// One source on its own, in the reading room: one built-in layer marks the
// document's figures, tables and equations, beside the reader's own notes.
// Opened from a run, the room can send a note to that run's panel; opened from a
// citation, it lands on the cited words.
import { computed, ref, watch } from 'vue'
import ReadingRoom from '../reading/ReadingRoom.vue'
import { useSourceNoun } from '../record/verify'
import { useSourceStore } from '../stores/source'
import PPage from '../ui/PPage.vue'
import PStatus from '../ui/PStatus.vue'
import PWorking from '../ui/PWorking.vue'
import { captioned } from './printed'
import { rememberedLayers, saveLayers, type SourceLayer, type SpanMark } from './layers'
import { factsOf } from './sourcesList'

const LAYER_KEY = 'protoneo.source.layers'

const props = defineProps<{ sourceId: string; focusSpanId: string | null; focusQuote?: string | null; runId?: string | null }>()
const room = ref<InstanceType<typeof ReadingRoom> | null>(null)
watch(
  () => [props.focusSpanId, props.focusQuote, room.value] as const,
  ([span, quote, r]) => span && quote && r?.showSpan(span, quote),
  { immediate: true },
)
const store = computed(() => useSourceStore(props.sourceId))
const objectsOn = ref(rememberedLayers(LAYER_KEY, [{ id: 'objects', label: 'Objects', on: true, count: 0 }]))

const marks = computed<SpanMark[]>(() =>
  store.value.structure.objects.flatMap((o) => {
    const spanId = o.span_id ?? o.caption_span_id
    if (!spanId) return []
    return [{ id: `object:${spanId}`, spanId, layer: 'objects', shape: 'object' as const, color: 'var(--pn-accent)', tint: 'accent' as const, label: captioned(o) }]
  }),
)
const facts = computed(() => (store.value.source ? factsOf(store.value.source) : []))
// The head waits for the paper's record, and the room under it waits too, so the
// title's lines never push the room down when they land. A failed read shows.
const waiting = computed(() => !store.value.source && store.value.status !== 'error')
const noun = useSourceNoun()
const status = computed(() => store.value.source?.status)
const layers = computed<SourceLayer[]>(() => objectsOn.value.map((l) => ({ ...l, count: marks.value.length })))

function toggle(id: string): void {
  objectsOn.value = objectsOn.value.map((l) => (l.id === id ? { ...l, on: !l.on } : l))
  saveLayers(LAYER_KEY, objectsOn.value)
}
</script>

<template>
  <PPage class="source-page" :crumbs="[{ label: 'Sources', to: '/sources' }]" flush wide compact :hold="waiting">
    <template #title><h1 :class="['name', 'pn-source-title', { waiting }]">{{ store.source?.title ?? (waiting ? '' : 'Source') }}</h1></template>
    <template #meta>
      <span v-if="waiting" class="pn-faint">Opening the {{ noun() }}</span>
      <span v-else class="paper" :title="`Source ${sourceId}`">
        <span class="pn-sign pn-sign--paper" aria-hidden="true" />
        <span class="pn-sr-only">The paper, as given:</span>
        <span v-for="f in facts" :key="f" class="fact">{{ f }}</span>
      </span>
      <PWorking v-if="status && status !== 'ready' && status !== 'failed'" inline label="Parsing the paper" />
      <PStatus v-else-if="status === 'failed'" status="failed" :label="`Could not parse: ${store.source?.error || 'the parser stopped without saying why'}`" />
      <RouterLink v-if="runId && !waiting" class="from-run" :to="{ name: 'run', params: { runId } }" title="Notes you send go to this run's panel">
        <span class="pn-sign pn-sign--pencil" aria-hidden="true" />Opened from a run
      </RouterLink>
    </template>
    <ReadingRoom
      ref="room"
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
  height: calc(100dvh - var(--pn-drive-h) - var(--pn-shell-gap));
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

.paper {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-3);
  min-width: 0;
  overflow: hidden;
}

.paper .pn-sign {
  height: 12px;
  margin-right: calc(-1 * var(--pn-space-1));
}

/* The title's place is held at the lines most titles take at this width. */
.name.waiting {
  min-height: 1lh;
}

@container shell-main (max-width: 1100px) {
  .name.waiting {
    min-height: 2lh;
  }
}

/* The line keeps a line's height before the facts arrive. */
.paper::after {
  content: '\200b';
}

/* Narrow: kind, pages and words; figures and tables wait for room rather than clip. */
@container shell-main (max-width: 560px) {
  .paper .fact:nth-child(n + 6) {
    display: none;
  }
}

.from-run {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-text-muted);
  text-decoration: none;
}

.from-run:hover {
  text-decoration: underline;
}

/* A phone keeps its height for the document. */
@media (max-width: 700px) {
  .source-page :deep(.head) {
    padding-block: var(--pn-space-2);
    gap: var(--pn-space-1);
  }

  /* The whole title, never cut: a phone sets most in two or three short lines. */
  .name {
    font-size: var(--pn-text-md);
    line-height: 1.25;
  }

  .name.waiting {
    min-height: 3lh;
  }
}
</style>
