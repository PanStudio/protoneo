<script setup lang="ts">
// A citation, set as a quote slip: the quote check hangs as the bullet, the
// quoted words follow in the source face, italic, clamped to two lines. Quiet
// when right, loud when wrong: a match is only its check; any other state is
// flagged in words under the quote, beside the locator. Clicking opens the span
// (through the record context when a citation is given); the full passage
// previews on hover.
import { computed, ref } from 'vue'
import type { LedgerCitation } from '../run/adapters'
import { useSourceStore } from '../stores/source'
import PHoverCard from '../ui/PHoverCard.vue'
import { useRecord } from './context'
import { useSourceNoun, verifyState } from './verify'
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

const noun = useSourceNoun()
const state = computed(() => verifyState(props.status, props.numbers ?? [], noun()))
const loud = computed(() => !!state.value && !state.value.quiet)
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
  <span :class="['pn-cite', state ? `k-${state.key}` : 'k-none', { loud }]">
    <PHoverCard width="420px" @open="onHoverOpen">
      <template #trigger>
        <button type="button" class="chip" :title="quote" :aria-label="state ? state.word : 'Open the cited passage'" @click="open">
          <VerifyMark v-if="state" :status="status" :numbers="numbers" />
          <span v-else class="bare" aria-hidden="true" />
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
    <span class="text">
      <q
        :class="['quote', { openable: canOpen }]"
        :style="{ '-webkit-line-clamp': lines, 'line-clamp': lines }"
        :title="quote"
        @click="canOpen && open($event)"
      >{{ quote }}</q>
      <span v-if="loud || locator || $slots.note" class="foot">
        <span v-if="loud" class="flag">{{ state!.word }}</span>
        <span v-if="locator" class="loc">{{ locator }}</span>
        <span v-if="$slots.note" class="note"><slot name="note" /></span>
      </span>
    </span>
  </span>
</template>

<style scoped>
/* Explicit resets: the run console's stylesheet also has a .pn-cite. */
.pn-cite {
  display: grid;
  grid-template-columns: 14px minmax(0, 1fr);
  column-gap: 10px;
  align-items: start;
  min-width: 0;
  padding: 0;
  border: 0;
  font: 400 var(--pn-text-sm) / 1.4 var(--pn-font);
  color: inherit;
  cursor: auto;
}

.chip {
  display: grid;
  place-items: center;
  width: 14px;
  height: 14px;
  margin-top: 0.3em;
  padding: 0;
  border: 0;
  border-radius: 2px;
  background: none;
  color: var(--pn-accent);
  cursor: pointer;
}

.chip:hover {
  box-shadow: 0 0 0 3px var(--pn-accent-soft);
  background: var(--pn-accent-soft);
}

/* The word is said once, under the quote; the bullet is only the shape. */
.chip :deep(.pn-verify) {
  padding: 0;
  background: none;
  vertical-align: 0;
}

.chip :deep(.word) {
  display: none;
}

/* An unchecked quotation still gets the source's double hairline as its bullet. */
.bare {
  width: 4px;
  height: 12px;
  border-inline: 1px solid var(--pn-own-source);
}

.text {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.quote {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font: italic 400 var(--pn-text-md) / 1.42 var(--pn-font-source);
  color: var(--pn-text);
  quotes: '\201C' '\201D';
}

.quote.openable {
  cursor: pointer;
}

.quote.openable:hover {
  color: var(--pn-accent);
}

.foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  line-height: 1.3;
}

.loc {
  font-family: var(--pn-font-mono);
  font-size: 12px;
  color: var(--pn-text-faint);
}

.note {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.flag {
  padding: 1px 7px;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-warn-soft);
  color: var(--pn-warn);
  font-weight: 550;
}

.k-contradicted .flag {
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
}

.k-unchecked .flag,
.k-uncited .flag {
  background: var(--pn-surface-muted);
  color: var(--pn-text-muted);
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
