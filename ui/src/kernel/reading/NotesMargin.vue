<script setup lang="ts">
// The reader's notes beside the pages, each level with the words it hangs on,
// pushed down just enough not to cover the one above. A click opens the note.
// They are the reader's ink: solid, raised, with an ink rule.
import { computed, onBeforeUnmount, ref } from 'vue'
import { stackCards } from './margin'
import ReadingText from './ReadingText.vue'
import type { Note } from './types'

const props = defineProps<{ notes: readonly Note[]; top: (spanId: string) => number | null; active: string | null }>()
const emit = defineEmits<{ open: [noteId: string] }>()

const GUESS = 64
const heights = ref(new Map<string, number>())

const items = computed(() =>
  props.notes.flatMap((note) => {
    const spanId = note.anchor.span_ids[0]
    const top = spanId ? props.top(spanId) : null
    return top === null ? [] : [{ id: note.note_id, top, height: heights.value.get(note.note_id) ?? GUESS, note }]
  }),
)
const placed = computed(() => stackCards(items.value))

const resize = 'ResizeObserver' in window
  ? new ResizeObserver((entries) => {
    const next = new Map(heights.value)
    let changed = false
    for (const entry of entries) {
      const el = entry.target as HTMLElement
      const id = el.dataset.marginNote
      if (id && next.get(id) !== el.offsetHeight) {
        next.set(id, el.offsetHeight)
        changed = true
      }
    }
    if (changed) heights.value = next
  })
  : null
const seen = new WeakSet<Element>()

function measure(el: unknown): void {
  if (!(el instanceof HTMLElement) || seen.has(el)) return
  seen.add(el)
  resize?.observe(el)
}

onBeforeUnmount(() => resize?.disconnect())
</script>

<template>
  <div class="margin-notes" aria-label="Your notes in the margin">
    <button
      v-for="item in items"
      :key="item.id"
      :ref="measure"
      type="button"
      class="card"
      :class="{ active: item.id === active }"
      :data-margin-note="item.id"
      :style="{ top: `${placed.get(item.id) ?? item.top}px` }"
      :title="item.note.body"
      @click="emit('open', item.id)"
    >
      <ReadingText class="body" :text="item.note.body" />
    </button>
  </div>
</template>

<style scoped>
.margin-notes {
  position: relative;
  height: 100%;
}

.card {
  position: absolute;
  left: 0;
  right: 0;
  display: block;
  padding: var(--pn-space-2) var(--pn-space-2) var(--pn-space-2) var(--pn-space-3);
  border: 0;
  border-left: 3px solid var(--pn-ink);
  border-radius: 0 var(--pn-radius-sm) var(--pn-radius-sm) 0;
  background: var(--pn-surface-raised);
  box-shadow: var(--pn-shadow-control);
  color: var(--pn-text);
  text-align: left;
  cursor: pointer;
  transition: top var(--pn-dur-2) var(--pn-ease);
}

.card:hover,
.card.active {
  outline: 1px solid var(--pn-ink-line);
}

.body {
  display: -webkit-box;
  -webkit-line-clamp: 5;
  line-clamp: 5;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

@media (prefers-reduced-motion: reduce) {
  .card {
    transition: none;
  }
}
</style>
