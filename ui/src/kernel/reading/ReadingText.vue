<script setup lang="ts">
// Text the reader or a model wrote: light markdown (paragraphs, lists, task boxes, bold,
// italic, code) as text nodes only, never HTML, with the writer's own line breaks kept.
// One paragraph stays one <p>, so a caller laying words beside it sees the same box.
import { computed, h, type VNode } from 'vue'
import { parseProse, type Block, type Inline } from '../record/prose'

const props = defineProps<{
  text: string
  /** Its task boxes can be ticked, each telling which, in the text's order. */
  tickable?: boolean
}>()
const emit = defineEmits<{ tick: [index: number] }>()
const blocks = computed(() => parseProse(props.text, { breaks: true, refs: false }))
const TASK = /^\[([ xX])\]\s+/

function words(items: Inline[]): (VNode | string)[] {
  return items.map((x) => (x.t === 'b' ? h('strong', x.text) : x.t === 'i' ? h('em', x.text) : x.t === 'code' ? h('code', x.text) : 'text' in x ? x.text : x.label))
}

/** "- [ ] ask the authors" reads as a box to tick, "- [x]" as one ticked. */
function item(items: Inline[], tasks: { n: number }): VNode {
  const first = items[0]
  const task = first?.t === 'text' ? TASK.exec(first.text) : null
  if (!task || first?.t !== 'text') return h('li', words(items))
  const done = task[1] !== ' '
  const index = tasks.n++
  const rest = [{ t: 'text' as const, text: first.text.slice(task[0].length) }, ...items.slice(1)]
  const box = props.tickable
    ? h('button', { type: 'button', class: 'box', 'aria-pressed': done, 'aria-label': 'Done', onClick: () => emit('tick', index) })
    : h('span', { class: 'box', role: 'img', 'aria-label': done ? 'Done:' : 'To do:' })
  return h('li', { class: ['task', { done }] }, [box, ...words(rest)])
}

function block(b: Block, tasks: { n: number }): VNode {
  if (b.type === 'p') return h('p', words(b.inline))
  if (b.type === 'h') return h('p', { class: 'head' }, words(b.inline))
  const items = b.items.map((x) => item(x, tasks))
  return b.type === 'ol' ? h('ol', { start: b.start }, items) : h('ul', items)
}

const single = computed(() => (blocks.value.length === 1 && blocks.value[0]!.type === 'p' ? blocks.value[0]!.inline : null))
const Words = () => words(single.value ?? [])
const Blocks = () => {
  const tasks = { n: 0 }
  return blocks.value.map((b) => block(b, tasks))
}
</script>

<template>
  <p v-if="single" class="text"><Words /></p>
  <div v-else class="text md"><Blocks /></div>
</template>

<style scoped>
.text {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.md > :deep(*) {
  margin: 0;
}

.md > :deep(* + *) {
  margin-top: 0.5em;
}

.md :deep(ul),
.md :deep(ol) {
  padding-left: 1.25em;
}

.md :deep(li + li) {
  margin-top: 0.15em;
}

.md :deep(.head),
.text :deep(strong) {
  font-weight: 600;
}

.text :deep(code) {
  padding: 0 0.25em;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface-muted);
  font: 0.9em var(--pn-font-mono);
}

.md :deep(.task) {
  list-style: none;
  position: relative;
}

.md :deep(.box) {
  position: absolute;
  top: 0.32em;
  left: -1.2em;
  width: 0.8em;
  height: 0.8em;
  padding: 0;
  border: 1.5px solid var(--pn-border-strong);
  border-radius: 3px;
  background: none;
}

.md :deep(button.box) {
  cursor: pointer;
}

/* A finger needs more than the box: the hit area reaches past it, the box stays small. */
.md :deep(button.box::after) {
  content: '';
  position: absolute;
  inset: -8px;
}

.md :deep(button.box:hover) {
  border-color: var(--pn-ink);
}

.md :deep(button.box:focus-visible) {
  outline: 2px solid var(--pn-ink);
  outline-offset: 2px;
}

.md :deep(.done .box) {
  border-color: var(--pn-ink);
  background: var(--pn-ink);
}

/* The tick, drawn as two strokes of the box's own ground. */
.md :deep(.done .box::before) {
  content: '';
  position: absolute;
  left: 0.2em;
  top: 0.02em;
  width: 0.2em;
  height: 0.4em;
  border: solid var(--pn-on-ink);
  border-width: 0 1.5px 1.5px 0;
  transform: rotate(45deg);
}

.md :deep(.done) {
  color: var(--pn-text-muted);
  text-decoration: line-through;
  text-decoration-color: var(--pn-border-strong);
}
</style>
