<script setup lang="ts">
// The ledger as an argument map. Shape says what an event is, color who said
// it, a hollow mark that its quotes failed verification, a faded mark that
// a later event withdrew or superseded it.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { LedgerEntry } from '../run/adapters'
import type { Roster } from '../run/display'
import { argumentMap, LANE_H, LEFT, linkPath, type MapNode } from './map'

const props = defineProps<{ entries: readonly LedgerEntry[]; roster: Roster; kinds: ReadonlySet<string>; selected: string | null }>()
const emit = defineEmits<{ select: [eventId: string] }>()

// Fit the map to the pane; very long records keep a minimum spacing and scroll.
const box = ref<HTMLElement | null>(null)
const width = ref(0)
let observer: ResizeObserver | null = null
onMounted(() => {
  if (!box.value || !('ResizeObserver' in window)) return
  observer = new ResizeObserver(([e]) => (width.value = e?.contentRect.width ?? 0))
  observer.observe(box.value)
})
onBeforeUnmount(() => observer?.disconnect())
const visible = computed(() => props.entries.filter((e) => props.kinds.has(e.kind)).length)
const step = computed(() => (width.value && visible.value ? Math.max(12, Math.min(40, (width.value - LEFT - 40) / visible.value)) : 26))
const map = computed(() => argumentMap(props.entries, props.roster.ids, (e) => props.kinds.has(e.kind), step.value))
const LINK_TONE: Record<string, string> = { challenge: 'var(--pn-signal)', correction: 'var(--pn-signal)', concession: 'var(--pn-ok)', support: 'var(--pn-ok)', answer: 'var(--pn-accent)' }

function shape(n: MapNode): string {
  const { x, y } = n
  switch (n.entry.kind) {
    case 'challenge':
    case 'correction':
      return `M${x} ${y - 7} L${x + 7} ${y + 6} L${x - 7} ${y + 6} Z`
    case 'question':
      return `M${x} ${y + 7} L${x + 7} ${y - 6} L${x - 7} ${y - 6} Z`
    case 'answer':
      return `M${x - 6} ${y - 6} h12 v12 h-12 Z`
    case 'concession':
      return `M${x} ${y - 7} L${x + 7} ${y} L${x} ${y + 7} L${x - 7} ${y} Z`
    case 'decision':
    case 'synthesis':
    case 'note':
      return `M${x - 3} ${y - 9} h6 v18 h-6 Z`
    case 'stance':
      return `M${x - 4} ${y - 4} h8 v8 h-8 Z`
    default:
      return `M${x - 6} ${y} a6 6 0 1 0 12 0 a6 6 0 1 0 -12 0`
  }
}

function hollow(n: MapNode): boolean {
  return n.entry.citations.some((c) => c.status === 'unverified' || c.status === 'contradicted') || n.entry.verification === 'unverified'
}

function tip(n: MapNode): string {
  const e = n.entry
  return `${e.eventId} · ${props.roster.label(e.speaker)} · ${e.kind}${e.criterionId ? ` on ${e.criterionId}` : ''}\n${e.text.slice(0, 200)}`
}
</script>

<template>
  <div ref="box" class="map pn-scroll-x">
    <svg :width="map.width" :height="map.height" role="img" aria-label="Argument map of the ledger">
      <g v-for="(lane, i) in map.lanes" :key="lane">
        <rect :x="0" :y="i * LANE_H" :width="map.width" :height="LANE_H" :class="['lane', { odd: i % 2 === 1 }]" />
        <text :x="8" :y="i * LANE_H + LANE_H / 2" dominant-baseline="middle" class="lname" :fill="roster.color(lane)">{{ roster.short(lane) }}</text>
      </g>
      <line :x1="LEFT" :x2="LEFT" :y1="0" :y2="map.height" class="rule" />
      <path
        v-for="(l, i) in map.links"
        :key="i"
        :d="linkPath(l)"
        :class="['link', { on: selected === l.from.entry.eventId || selected === l.to.entry.eventId }]"
        :style="{ stroke: LINK_TONE[l.kind] ?? 'var(--pn-text-faint)' }"
      />
      <g
        v-for="n in map.nodes"
        :key="n.entry.eventId"
        :class="['node', { on: selected === n.entry.eventId, off: n.entry.valid === false }]"
        tabindex="0"
        role="button"
        :aria-label="tip(n)"
        @click="emit('select', n.entry.eventId)"
        @keydown.enter="emit('select', n.entry.eventId)"
      >
        <title>{{ tip(n) }}</title>
        <path
          :d="shape(n)"
          :style="{ fill: hollow(n) ? 'var(--pn-surface)' : roster.color(n.entry.speaker), stroke: roster.color(n.entry.speaker) }"
        />
      </g>
    </svg>
  </div>
</template>

<style scoped>
.map {
  border: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

svg {
  display: block;
}

.lane {
  fill: transparent;
}

.lane.odd {
  fill: var(--pn-surface-muted);
}

.lname {
  font: 600 var(--pn-text-xs) var(--pn-font);
}

.rule {
  stroke: var(--pn-border);
}

.link {
  fill: none;
  stroke-width: 1.2;
  opacity: 0.45;
}

.link.on {
  opacity: 1;
  stroke-width: 2;
}

.node {
  cursor: pointer;
  outline: none;
}

.node path {
  stroke-width: 1.5;
}

.node:hover path,
.node:focus-visible path {
  stroke: var(--pn-text) !important;
  stroke-width: 2;
}

.node.on path {
  stroke: var(--pn-text) !important;
  stroke-width: 2.5;
}

.node.off {
  opacity: 0.35;
}
</style>
