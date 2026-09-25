<script setup lang="ts">
// Writer prose with live event references, rendered as text nodes only.
import { computed, h, type VNode } from 'vue'
import EventRef from './EventRef.vue'
import { parseProse, type Inline } from './prose'

const props = defineProps<{ text: string }>()
const blocks = computed(() => parseProse(props.text))

function spans(items: Inline[]): (VNode | string)[] {
  return items.map((x) => {
    if (x.t === 'text') return x.text
    if (x.t === 'ref') return h(EventRef, { ids: x.ids, label: x.label })
    if (x.t === 'b') return h('strong', x.text)
    if (x.t === 'i') return h('em', x.text)
    return h('code', x.text)
  })
}

function Render(): VNode[] {
  return blocks.value.map((b) => {
    if (b.type === 'p') return h('p', spans(b.inline))
    if (b.type === 'h') return h(`h${Math.min(6, b.level + 2)}`, spans(b.inline))
    return h(b.type, b.items.map((item) => h('li', spans(item))))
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

.prose :deep(strong) {
  font-weight: 600;
}
</style>
