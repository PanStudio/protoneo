<script setup lang="ts">
// The document's own structure as a list to move around by: outline, figures,
// tables, equations, references. Group open state is remembered per browser.
import { computed, ref, watch } from 'vue'
import PBadge from '../ui/PBadge.vue'
import PIcon from '../ui/PIcon.vue'
import type { HeadingEntry, ObjectEntry, ReferenceEntry, SourceStructure } from './adapters'
import { OBJECT_STATUS, REFERENCE_FLAG } from './navigator'

const props = defineProps<{
  structure: SourceStructure
  currentSpanId: string | null
  activeObject: ObjectEntry | null
  activeReference: ReferenceEntry | null
  storageKey?: string
  figureUrl: (spanId: string) => string
}>()
const emit = defineEmits<{ heading: [entry: HeadingEntry]; object: [entry: ObjectEntry]; reference: [entry: ReferenceEntry] }>()

const key = computed(() => (props.storageKey ? `${props.storageKey}:navigator` : null))

function readClosed(): Set<string> {
  if (!key.value) return new Set()
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(key.value) ?? '[]')
    return new Set(Array.isArray(parsed) ? parsed.map(String) : [])
  } catch {
    return new Set()
  }
}
const closed = ref(readClosed())

function toggle(id: string): void {
  const next = new Set(closed.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  closed.value = next
  if (!key.value) return
  try {
    localStorage.setItem(key.value, JSON.stringify([...next]))
  } catch {
    // The choice just lasts for this page view.
  }
}

const root = ref<HTMLElement | null>(null)
watch(
  () => props.currentSpanId,
  (id) => {
    if (id) root.value?.querySelector(`[data-heading="${CSS.escape(id)}"]`)?.scrollIntoView?.({ block: 'nearest' })
  },
  { flush: 'post' },
)

const figures = computed(() => props.structure.objects.filter((o) => o.kind === 'figure'))
const tables = computed(() => props.structure.objects.filter((o) => o.kind === 'table'))
const equations = computed(() => props.structure.objects.filter((o) => o.kind === 'equation'))
const objectGroups = computed(() => [
  { id: 'figures', label: 'Figures', items: figures.value, empty: 'No figures found.' },
  { id: 'tables', label: 'Tables', items: tables.value, empty: 'No tables found.' },
  { id: 'equations', label: 'Equations', items: equations.value, empty: 'No equations found.' },
])
</script>

<template>
  <nav ref="root" class="nav" aria-label="Document structure">
    <section class="group">
      <button type="button" class="head" :aria-expanded="!closed.has('outline')" @click="toggle('outline')">
        <PIcon :name="closed.has('outline') ? 'right' : 'down'" :size="14" />
        <span class="pn-label">Outline</span><span class="count">{{ structure.outline.length }}</span>
      </button>
      <template v-if="!closed.has('outline')">
        <p v-if="!structure.outline.length" class="none">No headings found.</p>
        <button
          v-for="h in structure.outline"
          :key="h.span_id"
          type="button"
          class="row heading"
          :class="{ on: h.span_id === currentSpanId }"
          :aria-current="h.span_id === currentSpanId ? 'location' : undefined"
          :data-heading="h.span_id"
          :style="{ paddingLeft: `calc(var(--pn-space-2) + ${Math.max(0, h.depth - 1)} * var(--pn-space-3))` }"
          @click="emit('heading', h)"
        >
          {{ h.title }}
        </button>
      </template>
    </section>

    <section v-for="g in objectGroups" :key="g.id" class="group">
      <button type="button" class="head" :aria-expanded="!closed.has(g.id)" @click="toggle(g.id)">
        <PIcon :name="closed.has(g.id) ? 'right' : 'down'" :size="14" />
        <span class="pn-label">{{ g.label }}</span><span class="count">{{ g.items.length }}</span>
      </button>
      <template v-if="!closed.has(g.id)">
        <p v-if="!g.items.length" class="none">{{ g.empty }}</p>
        <button
          v-for="o in g.items"
          :key="`${o.kind}:${o.label}:${o.span_id ?? o.caption_span_id}`"
          type="button"
          class="row object"
          :class="{ on: o === activeObject }"
          @click="emit('object', o)"
        >
          <img v-if="o.has_crop && o.span_id" class="thumb" :src="figureUrl(o.span_id)" alt="" loading="lazy" />
          <span class="what">
            <strong>{{ o.label }}</strong>
            <span v-if="o.caption" class="sub">{{ o.caption }}</span>
            <PBadge v-if="o.status !== 'parsed'" :tone="OBJECT_STATUS[o.status].tone">{{ OBJECT_STATUS[o.status].word }}</PBadge>
          </span>
        </button>
      </template>
    </section>

    <slot name="extra" />

    <section class="group">
      <button type="button" class="head" :aria-expanded="!closed.has('references')" @click="toggle('references')">
        <PIcon :name="closed.has('references') ? 'right' : 'down'" :size="14" />
        <span class="pn-label">References</span><span class="count">{{ structure.references.length }}</span>
      </button>
      <template v-if="!closed.has('references')">
        <p v-if="!structure.references.length" class="none">No reference list found.</p>
        <button
          v-for="r in structure.references"
          :key="r.span_id"
          type="button"
          class="row object"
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
      </template>
    </section>

  </nav>
</template>

<style scoped>
.nav {
  display: flex;
  flex-direction: column;
  padding-block: var(--pn-space-1);
}

.group {
  display: flex;
  flex-direction: column;
  border-bottom: 1px solid var(--pn-border);
  padding-bottom: var(--pn-space-1);
}

.head {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 40px;
  padding: 0 var(--pn-space-2);
  border: 0;
  background: none;
  color: var(--pn-text-faint);
  cursor: pointer;
}

.count {
  margin-left: auto;
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.none {
  padding: 0 var(--pn-space-2) var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.row {
  display: flex;
  gap: var(--pn-space-2);
  width: 100%;
  min-height: 40px;
  padding: 8px var(--pn-space-2);
  border: 0;
  border-left: 2px solid transparent;
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.35 var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.row:hover {
  background: var(--pn-surface-muted);
}

.row.on {
  border-left-color: var(--pn-accent);
  background: var(--pn-surface-muted);
  font-weight: 600;
}

.thumb {
  flex: none;
  width: 56px;
  height: 56px;
  object-fit: contain;
  background: var(--pn-page-ground);
  border: 1px solid var(--pn-border);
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
