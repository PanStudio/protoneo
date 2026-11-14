<script setup lang="ts">
// The contents folded to the page's edge: a thumb index, one tick for each
// top section, the one you are in drawn in ink. A tick names its section on
// hover and goes there on a click; the mark at the top opens the contents.
// A section you have read keeps a short ink tick, one partly read half of one.
import { computed, inject } from 'vue'
import type { HeadingEntry } from './adapters'
import { headingReadKey, sectionRead } from './navigator'
import { printed } from './printed'

const props = defineProps<{ outline: readonly HeadingEntry[]; currentSpanId: string | null }>()
const emit = defineEmits<{ open: []; heading: [entry: HeadingEntry] }>()

// The top sections: the shallowest depth with at least three headings, so a
// paper's title above its sections does not stand in for them.
const tops = computed(() => {
  const depths = [...new Set(props.outline.map((h) => h.depth))].sort((a, b) => a - b)
  const depth = depths.find((d) => props.outline.filter((h) => h.depth === d).length >= 3) ?? depths[0]
  return props.outline.filter((h) => h.depth === depth)
})

const readOf = inject(headingReadKey, () => null)
const WORD = { read: 'read', skimmed: 'partly read' } as const
// Each top section with the subsections under it, up to the next top one.
const reads = computed(() => {
  const at = tops.value.map((h) => props.outline.indexOf(h))
  return new Map(tops.value.map((h, i) => [h.span_id, sectionRead(props.outline.slice(at[i], at[i + 1] ?? props.outline.length).map((p) => readOf(p.span_id)))]))
})
const word = (spanId: string) => {
  const r = reads.value.get(spanId)
  return r === 'read' || r === 'skimmed' ? WORD[r] : null
}

const here = computed(() => {
  const at = props.outline.findIndex((h) => h.span_id === props.currentSpanId)
  let top: string | null = null
  for (const h of props.outline.slice(0, at + 1)) if (tops.value.includes(h)) top = h.span_id
  return top
})
</script>

<template>
  <nav class="rail" aria-label="Sections">
    <button type="button" class="open" title="Contents (O)" aria-label="Open the contents" aria-keyshortcuts="O" @click="emit('open')">§</button>
    <ol class="index">
      <li v-for="h in tops" :key="h.span_id">
        <button type="button" :class="['tick', reads.get(h.span_id), { on: h.span_id === here }]" :aria-current="h.span_id === here ? 'location' : undefined" @click="emit('heading', h)">
          <span class="line" aria-hidden="true" />
          <span :class="['name', { caps: printed(h.title).caps }]">{{ printed(h.title).text }}<span v-if="word(h.span_id)" class="state"> · {{ word(h.span_id) }}</span></span>
        </button>
      </li>
    </ol>
  </nav>
</template>

<style scoped>
.rail {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  height: 100%;
  padding-block: var(--pn-space-2);
}

.open {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  margin: 0 auto var(--pn-space-3);
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-lg) / 1 var(--pn-font-source);
  cursor: pointer;
  transition:
    background var(--pn-dur-1) var(--pn-ease),
    color var(--pn-dur-1) var(--pn-ease);
}

.open:hover {
  background: var(--pn-surface-muted);
  color: var(--pn-text);
}

.index {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.tick {
  position: relative;
  display: flex;
  align-items: center;
  width: 100%;
  height: 20px;
  padding: 0 0 0 var(--pn-space-3);
  border: 0;
  background: none;
  cursor: pointer;
}

.line {
  display: block;
  width: 12px;
  height: 2px;
  border-radius: 1px;
  background: var(--pn-border-strong);
  transition:
    width var(--pn-dur-2) var(--pn-ease-out),
    background var(--pn-dur-1) var(--pn-ease);
}

.tick.read .line {
  background: var(--pn-ink);
}

.tick.skimmed .line {
  background: linear-gradient(90deg, var(--pn-ink) 50%, var(--pn-border-strong) 50%);
}

.tick:hover .line,
.tick:focus-visible .line {
  width: 18px;
  background: var(--pn-text-muted);
}

.tick.on .line {
  width: 20px;
  background: var(--pn-ink);
}

/* The section's name slides out over the page's edge, set like a running head. */
.name {
  position: absolute;
  z-index: 20;
  top: 50%;
  left: calc(100% + 4px);
  max-width: 280px;
  padding: 4px 10px;
  border-radius: var(--pn-radius);
  background: var(--pn-surface-raised);
  box-shadow: var(--pn-shadow-float);
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.3 var(--pn-font-source);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  opacity: 0;
  pointer-events: none;
  transform: translate(-4px, -50%);
  transition:
    opacity var(--pn-dur-1) var(--pn-ease),
    transform var(--pn-dur-2) var(--pn-ease-out);
}

.tick:hover .name,
.tick:focus-visible .name {
  opacity: 1;
  transform: translate(0, -50%);
}

.state {
  color: var(--pn-text-muted);
}

.caps {
  font-variant-caps: small-caps;
  letter-spacing: 0.02em;
}

.tick:focus-visible {
  outline: 2px solid var(--pn-ink);
  outline-offset: -2px;
}
</style>
