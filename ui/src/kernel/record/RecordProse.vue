<script setup lang="ts">
// Writer prose with live event and span references rendered as chips, as text
// nodes only (never v-html). Writer prose is the panel's, so it is set in the
// interface face; only the source's own words take the serif.
import { computed, h, type VNode } from 'vue'
import { useRecord } from './context'
import EventRef from './EventRef.vue'
import { inlineProse, parseProse, type Inline } from './prose'
import { seatNodes } from './seats'

// The speaker, when known, names its "Panelist A" mentions as the seats they were.
// Inline runs the paragraphs together in one span, for a line-clamped quote.
const props = defineProps<{ text: string; speaker?: string | null; inline?: boolean }>()
const blocks = computed(() => parseProse(props.text))
const record = useRecord()

function spanLink(seq: number, label: string): VNode | string {
  const id = record?.spanId?.(seq) ?? null
  if (!id || !record) return label
  return h('button', { type: 'button', class: 'span-ref', title: `Open ${label} in the source`, onClick: () => record.openCitation({ spanId: id, eventId: null, quote: '', status: 'not_checked' }) }, label)
}

function spans(items: Inline[]): (VNode | string)[] {
  return items.flatMap((x) => {
    if (x.t === 'text') return seatNodes(x.text, props.speaker, record)
    if (x.t === 'ref') return h(EventRef, { ids: x.ids, label: x.label })
    if (x.t === 'span') return spanLink(x.seq, x.label)
    if (x.t === 'b') return h('strong', x.text)
    if (x.t === 'i') return h('em', x.text)
    return h('code', x.text)
  })
}

function Render(): VNode[] {
  if (props.inline) return [h('span', spans(inlineProse(props.text)))]
  return blocks.value.map((b) => {
    if (b.type === 'p') return h('p', spans(b.inline))
    if (b.type === 'h') return h(`h${Math.min(6, b.level + 2)}`, spans(b.inline))
    const items = b.items.map((item) => h('li', spans(item)))
    if (b.type === 'ol') return h('ol', { start: b.start }, items)
    return h('ul', items)
  })
}
</script>

<template>
  <span v-if="inline" class="prose-inline"><Render /></span>
  <div v-else class="prose pn-prose"><Render /></div>
</template>

<style scoped>
.prose {
  display: flex;
  flex-direction: column;
  gap: 0.75em;
  text-wrap: pretty;
  hyphens: auto;
}

.prose :deep(ul),
.prose :deep(ol) {
  margin: 0;
  padding-left: 1.3em;
  display: flex;
  flex-direction: column;
  gap: 0.35em;
}

.prose :deep(h3),
.prose :deep(h4),
.prose :deep(h5) {
  font-family: var(--pn-font);
  font-size: var(--pn-text-md);
  margin-top: 0.4em;
}

.prose :deep(.span-ref),
.prose-inline :deep(.span-ref) {
  display: inline-block;
  margin: 0 1px;
  padding: 0 4px;
  border: 0;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-accent-soft);
  color: var(--pn-accent);
  font: 500 max(13px, 0.8em) / 1.35 var(--pn-font-mono);
  font-style: normal;
  vertical-align: 0.05em;
  white-space: nowrap;
  cursor: pointer;
}

.prose :deep(.span-ref:hover),
.prose-inline :deep(.span-ref:hover) {
  box-shadow: inset 0 0 0 1px var(--pn-accent);
}

.prose :deep(strong),
.prose-inline :deep(strong) {
  font-weight: 600;
}
</style>
