<script setup lang="ts">
// The reader's own log of the paper: time on it, a strip of its sections as
// wide as their words, each read, skimmed or not yet, and first the sections the
// review leans on that the reader has not read. All of it is this browser's own
// count; nothing is sent anywhere.
import { computed, onMounted, ref } from 'vue'
import { sectionsFor, spentOn } from './clock'
import { spentLabel, stateOf, type ReadState } from './sections'

/** The spans the review rests on, with how often it cites each. */
const props = defineProps<{ sourceId: string; relied?: ReadonlyMap<string, number> | null }>()
const emit = defineEmits<{ heading: [spanId: string] }>()

const STATE: Record<ReadState, string> = { read: 'read', skimmed: 'skimmed', unread: 'not read yet' }
const spent = computed(() => spentOn(props.sourceId))
const sections = computed(() => sectionsFor(props.sourceId))

const cites = computed(() => {
  const by = new Map<string, number>()
  const of = sections.value?.of
  if (of) for (const [spanId, n] of props.relied ?? []) {
    const section = of.get(spanId)
    if (section) by.set(section, (by.get(section) ?? 0) + n)
  }
  return by
})
const rows = computed(() => {
  const list = sections.value?.list ?? []
  const top = Math.min(...list.map((s) => s.depth))
  return list.map((s) => {
    const seconds = spent.value.sections[s.spanId] ?? 0
    return { ...s, indent: s.depth - top, seconds, state: stateOf(seconds, s.words), cites: cites.value.get(s.spanId) ?? 0 }
  })
})
const read = computed(() => rows.value.filter((r) => r.state === 'read').length)
const skimmed = computed(() => rows.value.filter((r) => r.state === 'skimmed').length)
const owed = computed(() => rows.value.filter((r) => r.cites && r.state !== 'read').sort((a, b) => b.cites - a.cites).slice(0, 4))
// The popover's own focus-on-open runs before this lazy body arrives, so take it here.
const root = ref<HTMLElement | null>(null)
onMounted(() => root.value?.querySelector<HTMLElement>('button')?.focus({ preventScroll: true }))
const label = (r: (typeof rows.value)[number]) => `${r.title}: ${STATE[r.state]}${r.seconds >= 1 ? `, ${spentLabel(r.seconds)}` : ''}${r.cites ? `, cited ${r.cites} times in the review` : ''}`
</script>

<template>
  <div ref="root" class="log">
    <header class="top">
      <p class="pn-label">Your reading</p>
      <p class="sum">
        <b class="pn-num spent">{{ spent.total >= 1 ? spentLabel(spent.total) : 'No time yet' }}</b>
        <span v-if="rows.length">{{ read }} of {{ rows.length }} sections read<template v-if="skimmed">, {{ skimmed }} skimmed</template></span>
      </p>
    </header>

    <div v-if="rows.length" class="strip" role="img" :aria-label="`${read} of ${rows.length} sections read, ${skimmed} skimmed`">
      <span v-for="r in rows" :key="r.spanId" :class="['seg', r.state, { due: r.cites && r.state !== 'read' }]" :style="{ flexGrow: Math.max(r.words, 8) }" :title="label(r)" />
    </div>

    <section v-if="owed.length" class="owed" aria-label="Unread, and the review leans on it">
      <h3 class="pn-label">Unread, and the review leans on it</h3>
      <button v-for="r in owed" :key="r.spanId" type="button" class="row" :aria-label="label(r)" @click="emit('heading', r.spanId)">
        <span :class="['mark', r.state]" aria-hidden="true" />
        <span class="title">{{ r.title }}</span>
        <span class="aside">cited {{ r.cites }}×</span>
      </button>
    </section>

    <ol v-if="rows.length" class="sections" aria-label="Sections">
      <li v-for="r in rows" :key="r.spanId">
        <button type="button" class="row" :class="{ sub: r.indent }" :style="{ paddingLeft: `calc(var(--pn-space-2) + ${r.indent} * var(--pn-space-3))` }" :aria-label="label(r)" @click="emit('heading', r.spanId)">
          <span :class="['mark', r.state]" aria-hidden="true" />
          <span class="title">{{ r.title }}</span>
          <span v-if="r.seconds >= 1" class="aside">{{ spentLabel(r.seconds) }}</span>
        </button>
      </li>
    </ol>
    <p v-else class="how">This paper has no headings to count by.</p>

    <p class="how">
      Time counts while the pages are on screen and you are at them. A section is read once you have spent about two-fifths of its reading time on it.
      Kept in this browser.
    </p>
  </div>
</template>

<style scoped>
.log {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  /* Never past the window: the section list gives way first. */
  max-height: calc(var(--reka-popover-content-available-height, 80vh) - 2 * var(--pn-space-3));
  font-size: var(--pn-text-sm);
}

.log > * {
  flex-shrink: 0;
}

.top {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.top .pn-label,
.owed .pn-label {
  margin: 0;
  color: var(--pn-text-muted);
}

.sum {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-2);
  margin: 0;
  color: var(--pn-text-muted);
}

.spent {
  color: var(--pn-text);
  font-size: var(--pn-text-lg);
  font-weight: 600;
}

/* The paper as a strip of its sections, each as wide as its words. */
.strip {
  display: flex;
  gap: 1px;
  height: 10px;
}

.seg {
  flex: 1 1 0;
  min-width: 2px;
  background: var(--pn-border);
}

.seg.read {
  background: var(--pn-ink);
}

.seg.skimmed {
  background: repeating-linear-gradient(135deg, var(--pn-ink) 0 1px, transparent 1px 3px);
  box-shadow: inset 0 0 0 1px var(--pn-ink-line);
}

/* What the review leans on and the reader has not read is underscored in the strip. */
.seg.due {
  box-shadow: inset 0 -2px 0 var(--pn-warn);
}

.owed {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--pn-space-2);
  border-radius: var(--pn-radius-md);
  box-shadow: inset 2px 0 0 var(--pn-warn);
}

.sections {
  flex-shrink: 1;
  min-height: 6rem;
  max-height: 22rem;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  list-style: none;
  overscroll-behavior: contain;
}

.row {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  width: 100%;
  min-width: 0;
  padding: 4px var(--pn-space-2);
  border: 0;
  border-radius: var(--pn-radius-sm);
  background: none;
  color: var(--pn-text);
  font: 450 var(--pn-text-sm) / 1.35 var(--pn-font-source);
  text-align: left;
  cursor: pointer;
}

.row.sub {
  color: var(--pn-text-muted);
}

.row:hover {
  background: var(--pn-desk-hover);
  color: var(--pn-text);
}

.row:focus-visible {
  outline: var(--pn-focus-ring);
  outline-offset: -2px;
}

/* Ink for read, an ink hatch for skimmed, an empty ring for not yet. */
.mark {
  flex: none;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  box-shadow: inset 0 0 0 1.5px var(--pn-border-strong);
}

.mark.read {
  background: var(--pn-ink);
  box-shadow: none;
}

.mark.skimmed {
  background: repeating-linear-gradient(135deg, var(--pn-ink) 0 1px, transparent 1px 3px);
  box-shadow: inset 0 0 0 1.5px var(--pn-ink);
}

.title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.aside {
  flex: none;
  color: var(--pn-text-faint);
  font: 400 12px var(--pn-font-mono);
}

.owed .aside {
  color: var(--pn-warn);
}

.how {
  margin: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  line-height: 1.45;
}
</style>
