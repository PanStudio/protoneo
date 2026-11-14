<script setup lang="ts">
// The room's tools on the surface bar: find in the source, where you are in it,
// read the page alone, and the reading keys. An app adds its own after them. The
// place keeps its room from the start, so the bar never moves under the hand.
import { ref } from 'vue'
import type { PdfPosition } from '../source/PdfPane.vue'
import SourceSearch from '../source/SourceSearch.vue'
import PButton from '../ui/PButton.vue'
import ReadingProgress from './ReadingProgress.vue'

defineProps<{ sourceId: string; activeSpanId: string | null; position: PdfPosition | null; alone: boolean; paged?: boolean }>()
const emit = defineEmits<{ open: [spanId: string, quote: string]; heading: [spanId: string]; alone: []; help: [] }>()
const search = ref<InstanceType<typeof SourceSearch> | null>(null)

defineExpose({ focus: () => search.value?.focus() })
</script>

<template>
  <span class="tools">
    <SourceSearch ref="search" class="find" :source-id="sourceId" :active-span-id="activeSpanId" @open="(id, quote) => emit('open', id, quote)" />
    <ReadingProgress v-if="position" :position="position" :source-id="sourceId" @heading="emit('heading', $event)" />
    <span v-else-if="paged" class="hold" aria-hidden="true" />
    <PButton class="read" variant="ghost" icon="book" :aria-pressed="alone" aria-keyshortcuts="F" label="Read the page alone" title="Read the page alone (F)" @click="emit('alone')">
      <span class="word">Read</span><kbd aria-hidden="true">F</kbd>
    </PButton>
    <PButton class="keyed" variant="ghost" label="Reading keys (?)" @click="emit('help')">?</PButton>
    <slot />
  </span>
</template>

<style scoped>
.tools {
  /* The place's room: a page and the share seen, "p. 12 of 24 · 50% seen". */
  --pn-place-w: 10.5em;
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-width: 0;
  font-size: var(--pn-text-sm);
}

.find {
  flex: 0 1 260px;
  min-width: 120px;
}

.hold {
  flex: none;
  width: var(--pn-place-w);
}

.read kbd {
  margin-left: 6px;
  font-size: 10px;
}

.read[aria-pressed='true'] {
  color: var(--pn-ink);
  box-shadow: inset 0 -2px 0 var(--pn-ink);
}

/* A narrow page column sheds from the end of the line: Read's word, then its key
   and the keys button (? still opens them), then the share read beside the page. */
@container doc (max-width: 760px) {
  .read .word {
    display: none;
  }
}

@container doc (max-width: 700px) {
  .keyed,
  .read kbd {
    display: none;
  }
}

@container doc (max-width: 600px) {
  .tools {
    --pn-place-w: 6.5em;
  }
}

/* A phone has the search, the place and Read as a book; the keys need a keyboard. */
@container surface (max-width: 639px) {
  .find {
    flex: 1 1 auto;
    min-width: 0;
  }

  .keyed,
  .hold,
  .read .word,
  .read kbd {
    display: none;
  }
}
</style>
