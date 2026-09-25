<script setup lang="ts">
// Writer prose with live event references, rendered as text nodes only.
import { computed, h, type VNode } from 'vue'
import { useRecord } from './context'
import EventRef from './EventRef.vue'
import { parseProse, type Inline } from './prose'

const props = defineProps<{ text: string }>()
const blocks = computed(() => parseProse(props.text))
const record = useRecord()

function spanLink(seq: number, label: string): VNode | string {
  const id = record?.spanId?.(seq) ?? null
  if (!id || !record) return label
  return h('button', { type: 'button', class: 'span-ref', title: `Open ${label} in the source`, onClick: () => record.openCitation({ spanId: id, eventId: null, quote: '', status: 'not_checked' }) }, label)
}

function spans(items: Inline[]): (VNode | string)[] {
  return items.map((x) => {
    if (x.t === 'text') return x.text
    if (x.t === 'ref') return h(EventRef, { ids: x.ids, label: x.label })
    if (x.t === 'span') return spanLink(x.seq, x.label)
    if (x.t === 'b') return h('strong', x.text)
    if (x.t === 'i') return h('em', x.text)
    return h('code', x.text)
  })
}

function Render(): VNode[] {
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
  <div class="prose pn-read"><Render /></div>
</template>

<style scoped>
.prose {
  display: flex;
  flex-direction: column;
  gap: 0.75em;
  max-width: 68ch;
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

.prose :deep(.span-ref) {
  border: 0;
  padding: 0 1px;
  background: none;
  color: var(--pn-accent);
  font: 500 0.82em var(--pn-font-mono);
  text-decoration: underline dotted;
  text-underline-offset: 2px;
  cursor: pointer;
}

.prose :deep(strong) {
  font-weight: 600;
}
</style>
