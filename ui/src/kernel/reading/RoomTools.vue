<script setup lang="ts">
// The room's tools on the surface bar: find in the source, where you are in it,
// focus on the page alone, and the reading keys. An app adds its own after them.
import { ref } from 'vue'
import type { PdfPosition } from '../source/PdfPane.vue'
import SourceSearch from '../source/SourceSearch.vue'
import PButton from '../ui/PButton.vue'
import ReadingProgress from './ReadingProgress.vue'

defineProps<{ sourceId: string; activeSpanId: string | null; position: PdfPosition | null; alone: boolean }>()
const emit = defineEmits<{ open: [spanId: string]; alone: []; help: [] }>()
const search = ref<InstanceType<typeof SourceSearch> | null>(null)

defineExpose({ focus: () => search.value?.focus() })
</script>

<template>
  <span class="tools">
    <SourceSearch ref="search" class="find" :source-id="sourceId" :active-span-id="activeSpanId" @open="emit('open', $event)" />
    <ReadingProgress v-if="position" :position="position" :source-id="sourceId" />
    <PButton class="keyed" variant="ghost" :aria-pressed="alone" title="Focus (F)" @click="emit('alone')">{{ alone ? 'Leave focus' : 'Focus' }}</PButton>
    <PButton class="keyed" variant="ghost" label="Reading keys (?)" @click="emit('help')">?</PButton>
    <slot />
  </span>
</template>

<style scoped>
.tools {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-width: 0;
}

.find {
  flex: 0 1 260px;
  min-width: 120px;
}

/* A phone has the search and the place; keys and focus need a keyboard and room. */
@container surface (max-width: 639px) {
  .find {
    flex: 1 1 auto;
    min-width: 0;
  }

  .keyed {
    display: none;
  }
}
</style>
