<script setup lang="ts">
// A figure or table read beside the text that cites it. The object lies on a
// scrap of the paper; under it, every sentence that points to it, each number
// underlined by what the table makes of it, with a receipt: the cell that holds
// it, the two that give it, or none. Then the claims that rest on it.
import { computed, ref, shallowRef, watch } from 'vue'
import type { ObjectEntry, Span } from '../../../kernel/source/adapters'
import { OBJECT_STATUS } from '../../../kernel/source/navigator'
import PBadge from '../../../kernel/ui/PBadge.vue'
import { SUPPORT, type ClaimsMap } from './claimsMap'
import { powerParts, readObject, type Mention, type Num } from './objectRead'
import ObjectPlate from './ObjectPlate.vue'
import SupportGlyph from './SupportGlyph.vue'

const props = defineProps<{
  object: ObjectEntry
  spans: readonly Span[]
  figureUrl: (spanId: string) => string
  /** The page's claims map, once read; null hides the claims it bears on. */
  map: ClaimsMap | null
}>()
const emit = defineEmits<{ span: [spanId: string, quote: string | null]; claim: [nodeId: string] }>()

const byId = computed(() => new Map(props.spans.map((s) => [s.spanId, s])))
const read = computed(() => readObject(props.object, byId.value))
const table = computed(() => read.value.table)
const crop = computed(() => (props.object.has_crop && props.object.span_id ? props.figureUrl(props.object.span_id) : null))
const machine = computed(() => props.object.status === 'described' || props.object.status === 'decoded')

// A table checks best as cells; one that holds words reads best as printed.
const printed = ref(false)
watch(
  () => props.object,
  () => (printed.value = !!crop.value && !table.value?.numeric),
  { immediate: true },
)
const both = computed(() => !!crop.value && !!table.value)

/** The quoted numbers each cell holds, by their mark. */
const marks = computed(() => {
  const at = new Map<string, Num[]>()
  for (const n of read.value.quoted) for (const c of n.cells) at.set(`${c.row}:${c.col}`, [...(at.get(`${c.row}:${c.col}`) ?? []), n])
  return at
})
const lit = shallowRef<ReadonlySet<string>>(new Set())
const light = (values: readonly string[]) => (lit.value = new Set(values))

const said = (m: Mention) => m.pieces.map((p) => (typeof p === 'string' ? p : p.text)).join('')
const nums = (m: Mention) => m.pieces.filter((p): p is Num => typeof p !== 'string')
/** The numbers of a sentence a table checked, each with what it found. */
const receipt = (m: Mention) => (table.value?.numeric ? nums(m).filter((n, i, all) => all.findIndex((o) => o.value === n.value) === i) : [])
const where = (n: Num) => (n.cells.length > 1 ? `${n.cells[0]!.where}, and ${n.cells.length - 1} more` : (n.cells[0]?.where ?? ''))
const TITLE: Record<Num['check'], (n: Num) => string> = {
  in: (n) => `In the table: ${where(n)}`,
  worked: (n) => `Not in a cell; may be ${n.from}`,
  absent: () => 'In no cell of the table',
  described: () => 'Its description reads it too',
  unread: () => 'Its description does not read it',
}

const long = computed(() => read.value.description.length > 420)
const whole = ref(false)

const bears = computed(() => {
  const label = props.object.label
  const m = props.map
  if (!m) return []
  return [...m.contributions, ...m.claims].filter((c) => c.shown.some((s) => s.label === label) || c.backing.some((b) => b.shown.some((s) => s.label === label)))
})
</script>

<template>
  <article class="reader" :aria-label="object.label">
    <header class="top">
      <h2 class="name">{{ object.label }}</h2>
      <span v-if="object.page" class="page">p. {{ object.page }}</span>
      <PBadge :tone="OBJECT_STATUS[object.status].tone">{{ OBJECT_STATUS[object.status].word }}</PBadge>
      <div v-if="both" class="views" role="group" aria-label="Show the table">
        <button type="button" class="view" :aria-pressed="!printed" @click="printed = false">As cells</button>
        <button type="button" class="view" :aria-pressed="printed" @click="printed = true">As printed</button>
      </div>
    </header>

    <ObjectPlate :object="object" :table="table" :crop="crop" :printed="printed" :marks="marks" :lit="lit" />

    <section v-if="read.description" class="pn-pencil account">
      <p class="sig"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />{{ machine ? 'As the reading model describes it, not the paper’s words' : 'As the paper gives it' }}</p>
      <p :class="['words', { clamp: long && !whole, mono: object.kind === 'equation' }]">{{ read.description }}</p>
      <button v-if="long" type="button" class="more" :aria-expanded="whole" @click="whole = !whole">{{ whole ? 'Less' : 'All of it' }}</button>
    </section>
    <slot name="aids" :text="read.description" />

    <section class="pn-note text" aria-labelledby="reader-text">
      <h3 id="reader-text" class="pn-note-head">What the text says of it</h3>
      <p class="summary">{{ read.summary }}</p>
      <ol v-if="read.mentions.length" class="mentions">
        <li v-for="(m, i) in read.mentions" :key="`${m.spanId}:${i}`">
          <button
            type="button"
            class="said"
            @click="emit('span', m.spanId, said(m))"
            @mouseenter="light(nums(m).map((n) => n.value))"
            @focus="light(nums(m).map((n) => n.value))"
            @mouseleave="light([])"
            @blur="light([])"
          >
            <span class="words"
              ><template v-for="(p, k) in m.pieces" :key="k"
                ><template v-if="typeof p === 'string'"
                  ><template v-for="(q, j) in powerParts(p)" :key="j"><template v-if="j % 2">·10<sup>{{ q }}</sup></template><template v-else>{{ q }}</template></template></template
                ><span v-else :class="['num', p.check, { lit: lit.has(p.value) }]" :title="TITLE[p.check](p)" @mouseenter="light([p.value])"
                  >{{ p.text }}<sup v-if="p.mark" class="mark" aria-hidden="true">{{ p.mark }}</sup></span
                ></template
              ></span
            >
            <span v-if="m.page" class="at">p. {{ m.page }}</span>
          </button>
          <ul v-if="receipt(m).length" class="receipt">
            <li v-for="n in receipt(m)" :key="n.value" :class="n.check">
              <span class="figure">{{ n.text.split('e')[0] }}<template v-if="n.text.includes('e')">·10<sup>{{ n.text.split('e')[1] }}</sup></template><b v-if="n.mark" class="mark tag">{{ n.mark }}</b></span>
              <span v-if="n.check === 'in'">{{ where(n) }}</span>
              <span v-else-if="n.check === 'worked'">not in a cell; may be {{ n.from }}</span>
              <span v-else>in no cell of the table</span>
            </li>
          </ul>
        </li>
      </ol>
      <p v-if="object.kind === 'figure' && read.read" class="aside">A figure is read by eye, so nothing here is flagged.</p>
    </section>

    <section v-if="bears.length" class="claims" aria-labelledby="reader-claims">
      <h3 id="reader-claims" class="pn-label">Claims it bears on <span class="count">{{ bears.length }}</span></h3>
      <ul class="list">
        <li v-for="c in bears" :key="c.nodeId">
          <button type="button" class="claim" @click="emit('claim', c.nodeId)">
            <SupportGlyph :support="c.support" />
            <span class="label">{{ c.label }}</span>
            <span class="grade">{{ SUPPORT[c.support] }}</span>
          </button>
        </li>
      </ul>
    </section>
  </article>
</template>

<style scoped>
.reader {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}

.top {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-1) var(--pn-space-2);
}

.name {
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-lg);
  font-weight: 560;
  line-height: 1.2;
}

.page,
.at,
.count {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.views {
  display: inline-flex;
  margin-left: auto;
  border-radius: var(--pn-radius-sm);
  box-shadow: inset 0 0 0 1px var(--pn-border);
}

.view {
  min-height: 28px;
  padding: 0 var(--pn-space-2);
  border: 0;
  border-radius: var(--pn-radius-sm);
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-xs) var(--pn-font);
  cursor: pointer;
}

.view[aria-pressed='true'] {
  background: var(--pn-surface-raised);
  box-shadow: inset 0 0 0 1px var(--pn-border-strong);
  color: var(--pn-text);
}

.mark {
  margin-left: 2px;
  padding: 0 2px;
  border-radius: 2px;
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
  color: var(--pn-graphite);
  font: 600 0.62em / 1 var(--pn-font);
}

.tag {
  margin: 0 0 0 3px;
  vertical-align: 0.15em;
  font-size: 0.8em;
}

.num.lit {
  background: var(--pn-hl-on);
  border-radius: 2px;
}

.account {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--pn-space-1);
  padding-block: var(--pn-space-2);
  padding-right: var(--pn-space-3);
}

.sig {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-pencil-text);
  font-size: var(--pn-text-xs);
}

.words {
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.words.mono {
  font-family: var(--pn-font-mono);
}

.clamp {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 6;
  overflow: hidden;
}

.more {
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-xs) var(--pn-font);
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}

.text {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.summary,
.aside {
  color: var(--pn-pencil-text);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.aside {
  font-size: var(--pn-text-xs);
}

.mentions,
.receipt,
.list {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0;
  list-style: none;
}

.mentions {
  gap: var(--pn-space-3);
}

.said {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  width: calc(100% + var(--pn-space-2));
  padding: var(--pn-space-1) var(--pn-space-2);
  margin-left: calc(-1 * var(--pn-space-2));
  border: 0;
  border-radius: var(--pn-radius-sm);
  background: none;
  color: var(--pn-text);
  text-align: left;
  cursor: pointer;
}

.said:hover {
  background: var(--pn-desk-hover);
}

/* What the table makes of each number: held, worked out from two cells, or nowhere. */
.num {
  text-decoration-line: underline;
  text-decoration-thickness: 1.5px;
  text-underline-offset: 3px;
  text-decoration-color: var(--pn-graphite);
}

.num.worked {
  text-decoration-style: dashed;
}

.num.absent {
  text-decoration-style: dotted;
  text-decoration-color: var(--pn-warn);
  text-decoration-thickness: 2px;
}

.num.described {
  text-decoration-style: dotted;
}

.num.unread {
  text-decoration: none;
}

.receipt {
  gap: 2px;
  margin-top: var(--pn-space-1);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.4;
}

.receipt li {
  display: flex;
  gap: var(--pn-space-2);
  min-width: 0;
}

.figure {
  flex: none;
  min-width: 8ch;
  color: var(--pn-text);
  font-family: var(--pn-font-mono);
}

.receipt .absent {
  color: var(--pn-warn);
}

.claims {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

.claim {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: baseline;
  gap: var(--pn-space-2);
  width: calc(100% + var(--pn-space-2));
  min-height: 36px;
  padding: var(--pn-space-1) var(--pn-space-2);
  margin-left: calc(-1 * var(--pn-space-2));
  border: 0;
  border-radius: var(--pn-radius-sm);
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.4 var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.claim:hover {
  background: var(--pn-desk-hover);
}

.grade {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  white-space: nowrap;
}
</style>
