<script setup lang="ts">
// A citation: a mono locator chip in accent with the quote check square, then
// the quoted words in the source face, italic, clamped to two lines. Clicking
// opens the span (through the record context when a citation is given); the
// full quote previews on hover.
import { computed, ref } from 'vue'
import type { LedgerCitation } from '../run/adapters'
import { useSourceStore } from '../stores/source'
import PHoverCard from '../ui/PHoverCard.vue'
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
const previewOpened = ref(false)

const locator = computed(() => [props.page !== null ? `p. ${props.page}` : null, props.span].filter(Boolean).join(' · '))
const canOpen = computed(() => !!(props.citation?.spanId && record))
const sourceId = computed(() => {
  const sid = props.citation?.spanId ?? ''
  const idx = sid.lastIndexOf(':')
  return idx > 0 ? sid.slice(0, idx) : ''
})
const resolvedSpan = computed(() => {
  if (!previewOpened.value || !sourceId.value || !props.citation?.spanId) return null
  const store = useSourceStore(sourceId.value)
  return store.spans.find((s) => s.spanId === props.citation!.spanId) ?? null
})
const previewMeta = computed(() => {
  const pg = resolvedSpan.value?.locator.page ?? props.page
  const label = props.span ?? (resolvedSpan.value ? `s:${String(resolvedSpan.value.seq).padStart(3, '0')}` : null)
  return [pg !== null && pg !== undefined ? `p. ${pg}` : null, label].filter(Boolean).join(' · ')
})

function onHoverOpen(): void {
  previewOpened.value = true
  if (sourceId.value) {
    const store = useSourceStore(sourceId.value)
    if (store.status === 'idle') void store.load()
  }
}

function open(event: MouseEvent): void {
  const el = event.currentTarget as HTMLElement
  if (props.citation && canOpen.value) record!.openCitation(props.citation, el)
  emit('open', el)
}
</script>

<template>
  <span class="pn-cite">
    <PHoverCard width="420px" @open="onHoverOpen">
      <template #trigger>
        <button type="button" class="chip" :title="quote" @click="open">
          <span v-if="locator" class="loc">{{ locator }}</span>
          <VerifyMark :status="status" :numbers="numbers" />
        </button>
      </template>
      <div class="cite-preview">
        <div class="cite-head">
          <span class="pn-mono pn-faint">{{ previewMeta || 'Cited passage' }}</span>
          <VerifyMark :status="status" :numbers="numbers" />
        </div>
        <div class="pn-own--source pn-source cite-body">
          {{ resolvedSpan?.text || quote }}
        </div>
      </div>
    </PHoverCard>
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

:global(.pn-hover-card .cite-preview) {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

:global(.pn-hover-card .cite-head) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
}

:global(.pn-hover-card .cite-body) {
  font-size: var(--pn-text-md);
  max-height: 220px;
  overflow-y: auto;
}
</style>
