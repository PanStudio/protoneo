<script setup lang="ts">
// What the word under the pointer stands for, in the paper's own words: a
// citation marker's entries from the reference list, a term or acronym's
// definition where the paper gives it. It reads the text the pointer rests on,
// in the PDF's text layer or any passage marked data-peekable, so the page is
// never rewritten for it. A touch opens it with a tap.
import { computed, onBeforeUnmount, shallowRef, watch } from 'vue'
import { useSourceStore } from '../stores/source'
import type { ReferenceEntry } from '../source/adapters'
import { useAidsStore } from './aids'
import { aidsIn, misnamed, namedBefore, referenceLines, termsOf, type Cited, type MarkerFound, type Peek, type TermFound } from './peek'
import PeekSlip from './PeekSlip.vue'

const props = defineProps<{ host: HTMLElement | null; sourceId: string }>()
const emit = defineEmits<{ span: [spanId: string, quote: string | null]; reference: [entry: ReferenceEntry] }>()

const SHOW_MS = 180
const HIDE_MS = 250
const REGION = '.textLayer, [data-peekable]'

const store = computed(() => useSourceStore(props.sourceId))
const aids = computed(() => useAidsStore(props.sourceId))
const terms = computed(() => termsOf([...aids.value.notation, ...aids.value.glossary]))
const lines = computed(() => referenceLines(store.value.structure.references))
const byNumber = computed(() => new Map(store.value.structure.references.filter((r) => r.number != null).map((r) => [r.number!, r])))
const pageOf = computed(() => new Map(store.value.spans.map((s) => [s.spanId, s.locator.page])))
const shown = shallowRef<Peek | null>(null)
let frame = 0
let showTimer: ReturnType<typeof setTimeout> | undefined
let hideTimer: ReturnType<typeof setTimeout> | undefined

function cite(n: number): Cited {
  const entry = byNumber.value.get(n) ?? null
  return { n, entry, line: entry ? (lines.value.get(entry) ?? null) : null, page: entry ? (pageOf.value.get(entry.span_id) ?? null) : null }
}

// A text layer sets a line in several pieces, so what precedes a marker may sit
// in the pieces before its own.
function textBefore(node: Text, start: number, region: Element): string {
  let out = node.data.slice(0, start)
  const walk = document.createTreeWalker(region, NodeFilter.SHOW_TEXT)
  walk.currentNode = node
  for (let prev = walk.previousNode(); prev && out.length < 80; prev = walk.previousNode()) {
    const data = (prev as Text).data
    out = data + (/\s$/.test(data) || /^\s/.test(out) ? '' : ' ') + out
  }
  return out
}

// Text-layer spans overlap at small scales, so the caret APIs often name the
// neighbouring line; measuring each candidate's own box does not.
let found = new WeakMap<Text, (MarkerFound | TermFound)[]>()
watch(terms, () => (found = new WeakMap()))
function aidsOf(node: Text): (MarkerFound | TermFound)[] {
  let list = found.get(node)
  if (!list) found.set(node, (list = aidsIn(node.data, terms.value)))
  return list
}

/** The marker or term nearest a point, within `slop` pixels, when the point is on paper text. */
function lookup(x: number, y: number, target: EventTarget | null, slop: number): Peek | null {
  const region = target instanceof Element ? target.closest(REGION) : null
  if (!region || !props.host?.contains(region)) return null
  const probes = slop > 3 ? [[0, 0], [0, -slop], [0, slop], [-slop, 0], [slop, 0]] : [[0, 0]]
  const nodes = new Set<Text>()
  for (const [dx, dy] of probes) {
    for (const el of document.elementsFromPoint(x + dx!, y + dy!)) {
      if (region.contains(el)) for (const n of el.childNodes) if (n instanceof Text) nodes.add(n)
    }
  }
  const range = document.createRange()
  let best: { node: Text; hit: MarkerFound | TermFound; r: DOMRect; d: number } | null = null
  for (const node of nodes) {
    for (const hit of aidsOf(node)) {
      range.setStart(node, hit.start)
      range.setEnd(node, hit.end)
      for (const r of range.getClientRects()) {
        const d = Math.hypot(Math.max(r.left - x, 0, x - r.right), Math.max(r.top - y, 0, y - r.bottom))
        if (d > slop || (best && (d > best.d || (d === best.d && hit.end - hit.start <= best.hit.end - best.hit.start)))) continue
        best = { node, hit, r, d }
      }
    }
  }
  if (!best) return null
  const { node, hit, r } = best
  const at = { left: r.left, top: r.top, bottom: r.bottom, width: r.width, height: r.height }
  const key = `${node.parentElement?.textContent ?? ''}@${hit.start}`
  if ('numbers' in hit) {
    const cited = hit.numbers.map(cite)
    const wrong = misnamed(namedBefore(textBefore(node, hit.start, region)), cited.map((c) => c.entry), lines.value)
    return { key, at, kind: 'marker', label: node.data.slice(hit.start, hit.end), cited, misnamed: wrong }
  }
  return { key, at, kind: 'term', aid: hit.aid }
}

function hideSoon(): void {
  clearTimeout(showTimer)
  if (!shown.value || hideTimer) return
  hideTimer = setTimeout(() => (shown.value = null), HIDE_MS)
}

function hold(): void {
  clearTimeout(hideTimer)
  hideTimer = undefined
}

function offer(next: Peek | null, now: boolean): void {
  if (!next) return hideSoon()
  hold()
  if (shown.value?.key === next.key) return
  clearTimeout(showTimer)
  // Moving from one aid to the next swaps at once; a first one waits for the pointer to settle.
  if (now || shown.value) shown.value = next
  else showTimer = setTimeout(() => (shown.value = next), SHOW_MS)
}

function onMove(e: PointerEvent): void {
  if (e.pointerType !== 'mouse' || e.buttons !== 0) return
  const { clientX: x, clientY: y, target } = e
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => offer(lookup(x, y, target, 3), false))
}

function onTap(e: PointerEvent): void {
  if (e.pointerType === 'mouse' || document.getSelection()?.isCollapsed === false) return
  const next = lookup(e.clientX, e.clientY, e.target, e.pointerType === 'touch' ? 12 : 6)
  if (next) offer(next, true)
  else close()
}

function close(): void {
  clearTimeout(showTimer)
  hold()
  shown.value = null
}

const onKey = (e: KeyboardEvent) => e.key === 'Escape' && shown.value && close()
// A finger leaves the page as it lifts, so only a mouse leaving hides the slip.
const onLeave = (e: PointerEvent) => e.pointerType === 'mouse' && hideSoon()

watch(
  () => props.host,
  (el, was) => {
    was?.removeEventListener('pointermove', onMove)
    was?.removeEventListener('pointerleave', onLeave)
    was?.removeEventListener('pointerup', onTap)
    el?.addEventListener('pointermove', onMove, { passive: true })
    el?.addEventListener('pointerleave', onLeave)
    el?.addEventListener('pointerup', onTap)
  },
  { immediate: true },
)
window.addEventListener('scroll', close, { capture: true, passive: true })
window.addEventListener('keydown', onKey)
onBeforeUnmount(() => {
  props.host?.removeEventListener('pointermove', onMove)
  props.host?.removeEventListener('pointerleave', onLeave)
  props.host?.removeEventListener('pointerup', onTap)
  window.removeEventListener('scroll', close, { capture: true })
  window.removeEventListener('keydown', onKey)
  cancelAnimationFrame(frame)
  clearTimeout(showTimer)
  clearTimeout(hideTimer)
})

function open(spanId: string, quote: string | null): void {
  close()
  emit('span', spanId, quote)
}

function openEntry(entry: ReferenceEntry): void {
  close()
  emit('reference', entry)
}
</script>

<template>
  <Teleport to="body">
    <PeekSlip v-if="shown" :peek="shown" @hold="hold" @leave="hideSoon" @span="open" @reference="openEntry" />
  </Teleport>
</template>
