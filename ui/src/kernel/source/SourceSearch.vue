<script setup lang="ts">
// Find in the paper. The reader's words are looked up in the source's own
// passages as they type, in reading order, starting from where they are. Enter
// takes them to the next place and paints the words on the page, Shift+Enter
// back; the field keeps count ("3/21") and the arrows reopen the list.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, useId, watch } from 'vue'
import { useSourceNoun } from '../record/verify'
import { useSourceStore } from '../stores/source'
import type { Found, Part } from './find'
import { lookup } from './lookupLoad'
import { describedAs, sectionPaths } from './navigator'

const props = defineProps<{ sourceId: string; activeSpanId: string | null }>()
const emit = defineEmits<{ open: [spanId: string, quote: string] }>()

const store = computed(() => useSourceStore(props.sourceId))
const noun = useSourceNoun()
const id = useId()
const root = ref<HTMLElement | null>(null)
const field = ref<HTMLInputElement | null>(null)
const list = ref<HTMLElement | null>(null)
const q = ref('')
const asked = ref('')
let wait = 0
/** The matcher, fetched when the field is first used rather than with the page. */
const matcher = shallowRef<Awaited<ReturnType<typeof lookup>> | null>(null)
const want = () => void (matcher.value ?? lookup().then((m) => (matcher.value = m), () => undefined))
const excerpt = (f: Found, query: string): Part[] => matcher.value?.excerpt(f, query) ?? []
watch(q, (v) => {
  if (v.trim()) want()
  clearTimeout(wait)
  wait = window.setTimeout(() => (asked.value = v), v.trim() ? 120 : 0)
})
// Another source starts a fresh find.
watch(() => props.sourceId, () => (q.value = asked.value = ''))
const found = computed(() => (asked.value.trim() && matcher.value ? matcher.value.findIn(store.value.spans, asked.value) : null))
const open = ref(false)
/** The result under the list's cursor, and the one last opened on the page. */
const at = ref(-1)
const shown = ref(-1)

/** The first find at or after the passage in hand, as a find bar starts where you are. */
function start(): number {
  const seq = store.value.spans.find((s) => s.spanId === props.activeSpanId)?.seq ?? -1
  const i = found.value?.findIndex((f) => f.span.seq >= seq) ?? -1
  return Math.max(i, 0)
}

watch(found, (f) => {
  shown.value = -1
  at.value = f?.length ? start() : -1
  open.value = f !== null && document.activeElement === field.value
})

function go(i: number): void {
  const f = found.value?.[i]
  if (!f) return
  at.value = shown.value = i
  open.value = false
  emit('open', f.span.spanId, f.quote)
}

function step(by: 1 | -1): void {
  const n = found.value?.length ?? 0
  if (!n) return
  go(shown.value < 0 ? (by > 0 ? start() : (start() - 1 + n) % n) : (shown.value + by + n) % n)
}

function onKey(event: KeyboardEvent): void {
  const n = found.value?.length ?? 0
  if (event.isComposing) return
  if (event.key === 'Enter') {
    event.preventDefault()
    if (open.value && at.value >= 0 && !event.shiftKey) go(at.value)
    else step(event.shiftKey ? -1 : 1)
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    if (!n) return
    event.preventDefault()
    if (!open.value) {
      open.value = true
      at.value = shown.value >= 0 ? shown.value : start()
    } else at.value = Math.min(Math.max(at.value + (event.key === 'ArrowDown' ? 1 : -1), 0), n - 1)
  } else if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    open.value = false
  }
}

// The list hangs from the field's end, moved in to stay whole where the field sits near the screen's edge.
const shift = ref(0)
watch(open, (on) => {
  const r = on ? root.value?.getBoundingClientRect() : null
  if (r) shift.value = Math.max(0, 8 - (r.right - Math.min(420, window.innerWidth - 16)))
})
watch([at, open], () => nextTick(() => list.value?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' })))

const count = computed(() => {
  const n = found.value?.length
  if (n === undefined) return ''
  if (!n) return 'none'
  return shown.value >= 0 ? `${shown.value + 1}/${n}` : String(n)
})
const said = computed(() => {
  const n = found.value?.length
  if (n === undefined) return ''
  if (!n) return 'No passage holds these words.'
  return shown.value >= 0 ? `Passage ${shown.value + 1} of ${n}.` : `${n} passage${n === 1 ? '' : 's'}.`
})
/** The headings each passage sits under, by the outline once it is in; the parse's own path until then. */
const paths = computed(() => {
  const { outline } = store.value.structure
  return outline.length ? sectionPaths(outline, store.value.spans, store.value.source?.title ?? null) : null
})
/** Where a find is, and whether its words are the page's or a machine's description of a figure. */
const where = (i: number) => {
  const s = found.value![i]!.span
  const what = describedAs(s)
  const section = (paths.value?.get(s.spanId) ?? s.locator.sectionPath).at(-1)
  return [s.locator.page !== null ? `p. ${s.locator.page}` : null, what ? `${what}, as described` : section].filter(Boolean).join(' · ')
}

function onDoc(event: MouseEvent): void {
  if (root.value && !root.value.contains(event.target as Node)) open.value = false
}
// A field squeezed on a phone asks in one word rather than cutting its sentence.
const narrow = ref(false)
const sizes = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(([e]) => (narrow.value = (e?.contentRect.width ?? Infinity) < 150))
onMounted(() => {
  document.addEventListener('click', onDoc)
  if (root.value) sizes?.observe(root.value)
})
onBeforeUnmount(() => {
  clearTimeout(wait)
  document.removeEventListener('click', onDoc)
  sizes?.disconnect()
})

defineExpose({
  focus: () => {
    field.value?.focus()
    field.value?.select()
  },
})
</script>

<template>
  <div ref="root" class="search">
    <input
      ref="field" v-model="q" class="pn-input" type="search" role="combobox" autocomplete="off" spellcheck="false"
      :placeholder="narrow ? 'Find' : `Find in the ${noun()}`" :aria-label="`Find in the ${noun()}`"
      aria-autocomplete="list" :aria-expanded="open" :aria-controls="`${id}-list`" :aria-activedescendant="open && at >= 0 ? `${id}-${at}` : undefined"
      aria-keyshortcuts="/" :style="{ '--count': count.length }" @keydown="onKey" @focus="want(), (open = !!found)" @click="open = !!found"
    />
    <span class="count" aria-hidden="true">{{ count }}</span>
    <span class="pn-sr-only" role="status">{{ said }}</span>
    <div v-show="open" :id="`${id}-list`" ref="list" class="results" :style="{ right: `${-shift}px` }" role="listbox" :aria-label="`Passages that hold “${asked.trim()}”`">
      <p v-if="store.status !== 'ready'" class="pn-faint line">Reading the {{ noun() }}.</p>
      <p v-else-if="!found?.length" class="pn-faint line">No passage holds “{{ asked.trim() }}”.</p>
      <p v-else class="head" aria-hidden="true">
        <span>{{ found.length }} passage{{ found.length === 1 ? '' : 's' }}</span>
        <span class="pn-faint"><kbd>↵</kbd> next · <kbd>⇧↵</kbd> back</span>
      </p>
      <button
        v-for="(f, i) in found ?? []" :id="`${id}-${i}`" :key="f.span.spanId" type="button" role="option" tabindex="-1"
        :aria-selected="i === at" :class="['hit', { here: i === shown }]" @pointermove="at = i" @click="go(i)"
      >
        <span class="tag pn-faint">{{ where(i) }}</span>
        <span :class="['txt', { described: describedAs(f.span) }]"><template v-for="(p, k) in excerpt(f, asked)" :key="k"><mark v-if="p.hit">{{ p.text }}</mark><template v-else>{{ p.text }}</template></template></span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.search {
  position: relative;
  width: min(260px, 100%);
}

.search input {
  width: 100%;
  padding-right: calc(var(--count, 0) * 0.55em + var(--pn-space-3));
}

/* The search box's own clear button would sit under the count. */
.search input::-webkit-search-cancel-button {
  display: none;
}

.count {
  position: absolute;
  top: 50%;
  right: var(--pn-space-2);
  translate: 0 -50%;
  font: 500 var(--pn-text-xs) var(--pn-font-mono);
  font-variant-numeric: tabular-nums;
  color: var(--pn-text-muted);
  pointer-events: none;
}

.results {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  width: min(420px, 100vw - 16px);
  max-height: min(60vh, 34em);
  overflow: auto;
  overscroll-behavior: contain;
  padding: 6px;
  background: var(--pn-surface-raised);
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-shadow);
}

.line {
  padding: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.head {
  display: flex;
  justify-content: space-between;
  gap: var(--pn-space-2);
  padding: 2px var(--pn-space-2) 6px;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.head kbd {
  font: inherit;
  font-family: var(--pn-font-mono);
}

.hit {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--pn-space-2);
  border: 0;
  border-left: 2px solid transparent;
  border-radius: 0 var(--pn-radius-sm) var(--pn-radius-sm) 0;
  background: none;
  text-align: left;
  font: 400 var(--pn-text-sm) var(--pn-font);
  color: var(--pn-text);
  cursor: pointer;
}

.hit.here {
  border-left-color: var(--pn-border-strong);
}

.hit[aria-selected='true'] {
  border-left-color: var(--pn-accent);
  background: var(--pn-surface-muted);
}

.txt {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-sm);
  line-height: 1.4;
}

.txt.described {
  font-family: var(--pn-font);
  color: var(--pn-text-muted);
}

.txt mark {
  padding: 0 1px;
  border-radius: 2px;
  background: var(--pn-mark);
  color: var(--pn-mark-ink);
}

.tag {
  overflow: hidden;
  font-size: var(--pn-text-xs);
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>
