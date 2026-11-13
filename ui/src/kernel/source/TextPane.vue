<script setup lang="ts">
// The document column for sources without pages: LaTeX files or parsed Markdown,
// with marked spans highlighted. Their marks have no gutter, so the highlight
// and the inspector carry them.
import { computed, nextTick, ref } from 'vue'
import type { HeadingEntry, SourceFile, Span } from './adapters'
import type { Mark } from './highlight'
import LatexSource from './LatexSource.vue'
import type { PassageSelection, SpanMark } from './layers'
import MarkdownSource from './MarkdownSource.vue'
import { revealInPane } from './reveal'

const props = defineProps<{
  mode: 'latex' | 'markdown'
  files: readonly SourceFile[]
  markdown: string
  spans: readonly Span[]
  marks: readonly SpanMark[]
  outline: readonly HeadingEntry[]
  focusSpanId: string | null
}>()
const emit = defineEmits<{ passage: [selection: PassageSelection]; 'span-click': [spanId: string]; section: [spanId: string | null] }>()

const scroller = ref<HTMLElement | null>(null)

const markMap = computed(() => {
  const map = new Map<string, Mark>()
  for (const m of props.marks) {
    const had = map.get(m.spanId)
    map.set(m.spanId, {
      spanId: m.spanId,
      anchorIds: [...(had?.anchorIds ?? []), m.id],
      status: m.hollow || had?.status ? 'unverified' : null,
      focused: m.spanId === props.focusSpanId,
    })
  }
  const focus = props.focusSpanId
  if (focus && !map.has(focus)) map.set(focus, { spanId: focus, anchorIds: [], status: null, focused: true })
  return map
})

function onSpan(spanId: string): void {
  const picked = document.getSelection()
  if (!picked || picked.isCollapsed) {
    emit('span-click', spanId)
    return
  }
  const quote = picked.toString().replace(/\s+/g, ' ').trim() || null
  const range = picked.getRangeAt(0)
  const touched = Array.from(scroller.value?.querySelectorAll<HTMLElement>('[data-span-id]') ?? [])
    .filter((el) => range.intersectsNode(el))
    .map((el) => el.dataset.spanId ?? '')
  emit('passage', { spanIds: touched.length ? touched : [spanId], quote, page: null })
}

function onScroll(): void {
  const el = scroller.value
  if (!el) return
  const top = el.getBoundingClientRect().top + 8
  let best = props.outline[0]?.span_id ?? null
  for (const h of props.outline) {
    const target = el.querySelector(`[data-span-id="${CSS.escape(h.span_id)}"]`)
    if (target && target.getBoundingClientRect().top <= top) best = h.span_id
  }
  emit('section', best)
}

async function reveal(spanId: string, block: 'center' | 'start' = 'center'): Promise<void> {
  await nextTick()
  revealInPane(scroller.value?.querySelector(`[data-span-id="${CSS.escape(spanId)}"]`), block)
}

defineExpose({ reveal })
</script>

<template>
  <div ref="scroller" class="text" tabindex="0" role="region" aria-label="Document text" @scroll.passive="onScroll">
    <LatexSource v-if="mode === 'latex'" :files="files" :spans="spans" :marks="markMap" @span-click="onSpan" />
    <MarkdownSource v-else :text="markdown" :spans="spans" :marks="markMap" @span-click="onSpan" />
  </div>
</template>

<style scoped>
.text {
  height: 100%;
  overflow: auto;
  padding: var(--pn-space-4);
}
</style>
