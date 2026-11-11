<script setup lang="ts">
// A citation: a mono locator chip in accent with the quote check square, then
// the quoted words in the source face, italic, clamped to two lines. Clicking
// opens the span (through the record context when a citation is given); the
// full quote previews on hover.
import { computed } from 'vue'
import type { LedgerCitation } from '../run/adapters'
import { useRecord } from './context'
import VerifyMark from './VerifyMark.vue'

const props = withDefaults(
  defineProps<{
    quote: string
    status?: string | null
    /** Page number in the source, when known. */
    page?: number | null
    /** Span label as written in prose, e.g. "s:042". */
    span?: string | null
    numbers?: readonly string[] | null
    /** Opened through the record context on click. */
    citation?: LedgerCitation | null
    lines?: number
  }>(),
  { status: null, page: null, span: null, numbers: null, citation: null, lines: 2 },
)
const emit = defineEmits<{ open: [origin: HTMLElement] }>()
const record = useRecord()

const locator = computed(() => [props.page !== null ? `p. ${props.page}` : null, props.span].filter(Boolean).join(' · '))
const canOpen = computed(() => !!(props.citation?.spanId && record))

function open(event: MouseEvent): void {
  const el = event.currentTarget as HTMLElement
  if (props.citation && canOpen.value) record!.openCitation(props.citation, el)
  emit('open', el)
}
</script>

<template>
  <span class="pn-cite">
    <button type="button" class="chip" :title="quote" @click="open">
      <span v-if="locator" class="loc">{{ locator }}</span>
      <VerifyMark :status="status" :numbers="numbers" />
    </button>
    <q
      :class="['quote', { openable: canOpen }]"
      :style="{ '-webkit-line-clamp': lines, 'line-clamp': lines }"
      :title="quote"
      @click="canOpen && open($event)"
    >{{ quote }}</q>
  </span>
</template>

<style scoped>
.pn-cite {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  min-width: 0;
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-height: 24px;
  padding: 1px var(--pn-space-2);
  border: 1px solid var(--pn-accent-soft);
  background: var(--pn-accent-soft);
  color: var(--pn-accent);
  font: 500 var(--pn-text-xs) / 1.2 var(--pn-font-mono);
  cursor: pointer;
}

.chip:hover {
  border-color: var(--pn-accent);
}

.chip :deep(.pn-verify) {
  font-family: var(--pn-font);
}

.quote {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font: italic 400 var(--pn-text-md) / 1.45 var(--pn-font-source);
  color: var(--pn-text);
  quotes: '\201C' '\201D';
}

.quote.openable {
  cursor: pointer;
}

.quote.openable:hover {
  color: var(--pn-accent);
}
</style>
