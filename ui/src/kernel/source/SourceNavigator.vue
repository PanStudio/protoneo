<script setup lang="ts">
// The document's own structure as a list to move around by: outline, figures,
// tables, equations, references. Only the outline starts open, set lightly like
// a contents page; which groups are open is remembered per browser. A heading
// you have read carries an ink dot, one you skimmed an ink hatch.
import { computed, inject, provide, ref, watch } from 'vue'
import PBadge from '../ui/PBadge.vue'
import PIcon from '../ui/PIcon.vue'
import type { HeadingEntry, ObjectEntry, ReferenceEntry, SourceStructure } from './adapters'
import { captionOf, printed } from './printed'
import NavGroup from './NavGroup.vue'
import { headingReadKey, navGroupsKey, OBJECT_STATUS, REFERENCE_FLAG } from './navigator'
import { revealInPane } from './reveal'

const props = defineProps<{
  structure: SourceStructure
  currentSpanId: string | null
  activeObject: ObjectEntry | null
  activeReference: ReferenceEntry | null
  storageKey?: string
  figureUrl: (spanId: string) => string
  /** Whether the contents can fold away to the page's edge. */
  foldable?: boolean
}>()
const emit = defineEmits<{ heading: [entry: HeadingEntry]; object: [entry: ObjectEntry]; reference: [entry: ReferenceEntry]; fold: [] }>()

const key = computed(() => (props.storageKey ? `${props.storageKey}:contents` : null))

function readOpen(): Set<string> {
  const fallback = new Set(['outline'])
  if (!key.value) return fallback
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(key.value) ?? 'null')
    return Array.isArray(parsed) ? new Set(parsed.map(String)) : fallback
  } catch {
    return fallback
  }
}
const open = ref(readOpen())

function toggle(id: string): void {
  const next = new Set(open.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  open.value = next
  if (!key.value) return
  try {
    localStorage.setItem(key.value, JSON.stringify([...next]))
  } catch {
    // The choice just lasts for this page view.
  }
}

provide(navGroupsKey, { open, toggle })
const readOf = inject(headingReadKey, () => null)
const reads = computed(() => {
  const out = new Map<string, 'read' | 'skimmed'>()
  for (const h of props.structure.outline) {
    const r = readOf(h.span_id)
    if (r === 'read' || r === 'skimmed') out.set(h.span_id, r)
  }
  return out
})

const root = ref<HTMLElement | null>(null)
watch(
  () => props.currentSpanId,
  (id) => {
    if (id) revealInPane(root.value?.querySelector(`[data-heading="${CSS.escape(id)}"]`), 'nearest')
  },
  { flush: 'post' },
)

// Sub-sections step in and go quiet, so the paper's own sections carry the list.
const top = computed(() => Math.min(...props.structure.outline.map((h) => h.depth)))

const figures = computed(() => props.structure.objects.filter((o) => o.kind === 'figure'))
const tables = computed(() => props.structure.objects.filter((o) => o.kind === 'table'))
const equations = computed(() => props.structure.objects.filter((o) => o.kind === 'equation'))
const objectGroups = computed(() => [
  { id: 'figures', label: 'Figures', items: figures.value, empty: 'No figures found.' },
  { id: 'tables', label: 'Tables', items: tables.value, empty: 'No tables found.' },
  { id: 'equations', label: 'Equations', items: equations.value, empty: 'No equations found.' },
])
const captions = computed(() => new Map(props.structure.objects.map((o) => [o, captionOf(o)])))
const titles = computed(() => new Map(props.structure.outline.map((h) => [h.span_id, printed(h.title)])))
</script>

<template>
  <nav ref="root" class="nav" aria-label="Document structure">
    <div class="top">
      <span class="pn-label">Contents</span>
      <button v-if="foldable" type="button" class="fold" title="Fold the contents (O)" aria-label="Fold the contents" aria-keyshortcuts="O" @click="emit('fold')">
        <PIcon name="left" :size="14" />
      </button>
    </div>
    <NavGroup id="outline" label="Outline" :count="structure.outline.length">
      <p v-if="!structure.outline.length" class="pn-nav-none">No headings found.</p>
      <button
        v-for="h in structure.outline"
        :key="h.span_id"
        type="button"
        class="pn-nav-row heading"
        :class="{ on: h.span_id === currentSpanId, sub: h.depth > top }"
        :aria-current="h.span_id === currentSpanId ? 'location' : undefined"
        :data-heading="h.span_id"
        :style="{ paddingLeft: `calc(var(--pn-space-2) + ${Math.max(0, h.depth - top)} * var(--pn-space-3))` }"
        @click="emit('heading', h)"
      >
        <span :class="{ caps: titles.get(h.span_id)?.caps }">{{ titles.get(h.span_id)?.text ?? h.title }}</span><template v-if="reads.has(h.span_id)"><span :class="['seen', reads.get(h.span_id)]" aria-hidden="true" /><span class="pn-sr-only">, {{ reads.get(h.span_id) }}</span></template>
      </button>
    </NavGroup>

    <NavGroup v-for="g in objectGroups" :id="g.id" :key="g.id" :label="g.label" :count="g.items.length">
      <p v-if="!g.items.length" class="pn-nav-none">{{ g.empty }}</p>
      <button
        v-for="o in g.items"
        :key="`${o.kind}:${o.label}:${o.span_id ?? o.caption_span_id}`"
        type="button"
        class="pn-nav-row"
        :class="{ on: o === activeObject }"
        @click="emit('object', o)"
      >
        <img v-if="o.has_crop && o.span_id" class="thumb" :src="figureUrl(o.span_id)" alt="" loading="lazy" />
        <span class="what">
          <strong>{{ o.label }}</strong>
          <span v-if="captions.get(o)" :class="['sub', { caps: captions.get(o)!.caps }]">{{ captions.get(o)!.text }}</span>
          <PBadge v-if="o.status !== 'parsed'" :tone="OBJECT_STATUS[o.status].tone">{{ OBJECT_STATUS[o.status].word }}</PBadge>
        </span>
      </button>
    </NavGroup>

    <slot name="extra" />

    <NavGroup id="references" label="References" :count="structure.references.length">
      <p v-if="!structure.references.length" class="pn-nav-none">No reference list found.</p>
      <button
        v-for="r in structure.references"
        :key="r.span_id"
        type="button"
        class="pn-nav-row"
        :class="{ on: r === activeReference }"
        @click="emit('reference', r)"
      >
        <span class="what">
          <span class="sub ref"><template v-if="r.number !== null && r.number !== undefined">[{{ r.number }}] </template>{{ r.text }}</span>
          <span v-if="r.flags.length" class="flags">
            <PBadge v-for="f in r.flags" :key="f" tone="warn">{{ REFERENCE_FLAG[f] }}</PBadge>
          </span>
        </span>
      </button>
    </NavGroup>
  </nav>
</template>

<style scoped>
.nav {
  display: flex;
  flex-direction: column;
  padding-bottom: var(--pn-space-3);
}

.top {
  position: sticky;
  z-index: 1;
  top: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 40px;
  padding: 0 var(--pn-space-1) 0 var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-bg);
}

.fold {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text-faint);
  cursor: pointer;
}

.fold:hover {
  background: var(--pn-surface-muted);
  color: var(--pn-text);
}

/* Headings are the source's own words, so the outline is set like a contents page.
   The end keeps room for the reading mark, so a title never rewraps when one comes. */
.heading {
  position: relative;
  min-height: 28px;
  padding-right: calc(var(--pn-space-2) + 12px);
  padding-block: 4px;
  color: var(--pn-text);
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-sm);
  line-height: 1.3;
}

.heading.sub {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

/* Ink for read, an ink hatch for skimmed, as in your reading log; nothing for not yet. */
.seen {
  position: absolute;
  top: 11px;
  right: var(--pn-space-2);
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--pn-ink);
}

.seen.skimmed {
  background: repeating-linear-gradient(135deg, var(--pn-ink) 0 1px, transparent 1px 3px);
  box-shadow: inset 0 0 0 1.25px var(--pn-ink);
}

.thumb {
  flex: none;
  width: 56px;
  height: 56px;
  object-fit: contain;
  background: var(--pn-page-ground);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-sm);
}

.what {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  min-width: 0;
}

.sub {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
}

.caps {
  font-variant-caps: small-caps;
  letter-spacing: 0.02em;
}

.ref {
  -webkit-line-clamp: 3;
  line-clamp: 3;
}

.flags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
</style>
