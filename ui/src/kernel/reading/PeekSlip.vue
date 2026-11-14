<script setup lang="ts">
// The slip a peek shows: a reference in one line with the entry as printed
// under it, or a term with the paper's definition. Light in either theme, set
// in the paper's type, because these are the paper's words.
import { computed } from 'vue'
import type { ReferenceEntry } from '../source/adapters'
import type { Peek, ReferenceLine } from './peek'

const props = defineProps<{ peek: Peek }>()
const emit = defineEmits<{ span: [spanId: string, quote: string | null]; reference: [entry: ReferenceEntry]; hold: []; leave: [] }>()

const above = computed(() => props.peek.at.bottom > window.innerHeight - 240)
const place = computed(() => {
  const at = props.peek.at
  const left = `clamp(8px, ${at.left - 12}px, calc(100vw - var(--peek-w) - 8px))`
  return above.value ? { left, bottom: `${window.innerHeight - at.top + 6}px` } : { left, top: `${at.bottom + 6}px` }
})
const lit = computed(() => {
  const at = props.peek.at
  return { left: `${at.left - 1}px`, top: `${at.top}px`, width: `${at.width + 2}px`, height: `${at.height}px` }
})
const one = computed(() => (props.peek.kind === 'marker' && props.peek.cited.length === 1 ? props.peek.cited[0]! : null))
const termPage = computed(() => (props.peek.kind === 'term' ? (props.peek.aid.citation.page ?? null) : null))

function where(entry: ReferenceEntry): string {
  if (entry.doi) return `doi ${entry.doi}`
  try {
    return new URL(entry.url ?? '').host.replace(/^www\./, '')
  } catch {
    return 'Link'
  }
}
const credit = (line: ReferenceLine) => [line.who, line.year].filter(Boolean).join(' ')
</script>

<template>
  <span class="lit" :style="lit" aria-hidden="true" />
  <div class="peek pn-paper" :class="{ above }" :style="place" role="note" :aria-label="peek.kind === 'term' ? `${peek.aid.term}, as the paper defines it` : `Reference ${peek.label}`" @pointerenter="emit('hold')" @pointerleave="emit('leave')">
    <template v-if="peek.kind === 'marker'">
      <p class="head"><span class="pn-label">{{ peek.cited.length > 1 ? 'References' : 'Reference' }}</span> <span class="tag">{{ peek.label }}</span><span v-if="one?.page" class="pg">p. {{ one.page }}</span></p>
      <p v-if="peek.misnamed" class="misnamed">
        The text names {{ peek.misnamed.name }} here, but {{ peek.cited.length > 1 ? 'none of these entries is' : 'this entry is not' }} by {{ peek.misnamed.name }}.
        {{ peek.misnamed.name }} is first author of
        <template v-for="(e, i) in peek.misnamed.leads" :key="e.number ?? i"><template v-if="i">{{ i === peek.misnamed.leads.length - 1 ? ' and ' : ', ' }}</template><button type="button" class="lead" @click="emit('reference', e)">[{{ e.number }}]</button></template>.
      </p>
      <template v-if="one?.entry && one.line">
        <button type="button" class="entry whole" @click="emit('reference', one.entry)">
          <span v-if="credit(one.line)" class="who">{{ credit(one.line) }}</span>
          <span class="title">{{ one.line.title }}</span>
        </button>
        <p class="full">{{ one.entry.text }}</p>
        <p class="foot">
          <a v-if="one.entry.doi || one.entry.url" class="out" :href="one.entry.doi ? `https://doi.org/${one.entry.doi}` : one.entry.url!" target="_blank" rel="noopener noreferrer">{{ where(one.entry) }}<span class="pn-sr-only"> (opens a new tab)</span></a>
          <span v-else class="flag">No DOI or link given</span>
          <button type="button" class="go" @click="emit('reference', one.entry)">In the list</button>
        </p>
      </template>
      <ul v-else class="list">
        <li v-for="c in peek.cited" :key="c.n">
          <button v-if="c.entry && c.line" type="button" class="entry row" @click="emit('reference', c.entry)">
            <span class="n">[{{ c.n }}]</span><span class="who">{{ credit(c.line) }}</span><span class="title">{{ c.line.title }}</span>
          </button>
          <p v-else class="entry row missing"><span class="n">[{{ c.n }}]</span>Not in the reference list</p>
        </li>
      </ul>
    </template>
    <template v-else>
      <p class="head"><span class="pn-label">As the paper defines it</span><span v-if="termPage" class="pg">p. {{ termPage }}</span></p>
      <p class="def"><span class="term">{{ peek.aid.term }}</span> <span class="meaning">{{ peek.aid.meaning }}</span></p>
      <p class="foot"><button type="button" class="go" @click="emit('span', peek.aid.citation.span_id, peek.aid.citation.quote)">Where it is defined</button></p>
    </template>
  </div>
</template>

<style scoped>
/* The word explained, marked as with a highlighter on the page itself. */
.lit {
  position: fixed;
  z-index: 64;
  border-radius: 2px;
  background: var(--pn-page-hl-on);
  mix-blend-mode: multiply;
  pointer-events: none;
}

/* A slip torn from the paper: its words, in its type, light in either theme. */
.peek {
  --peek-w: min(26rem, calc(100vw - 16px));
  position: fixed;
  z-index: 65;
  width: var(--peek-w);
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-4);
  border-radius: var(--pn-radius-md);
  box-shadow:
    inset 0 0 0 1px var(--pn-border),
    var(--pn-shadow-float);
  color-scheme: light;
  animation: rise var(--pn-dur-1) var(--pn-ease-out);
}

.peek.above {
  animation-name: drop;
}

@keyframes rise {
  from { opacity: 0; transform: translateY(-3px); }
}

@keyframes drop {
  from { opacity: 0; transform: translateY(3px); }
}

p {
  margin: 0;
}

.head {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
}

.tag,
.n {
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
  color: var(--pn-text-muted);
}

.pg {
  margin-left: auto;
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.entry {
  border: 0;
  background: none;
  padding: 0;
  color: inherit;
  text-align: left;
  cursor: pointer;
}

.whole {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.who {
  font: 600 var(--pn-text-sm) var(--pn-font);
}

.title {
  font-family: var(--pn-font-source);
  font-style: italic;
  font-size: var(--pn-text-read);
  line-height: 1.35;
}

.whole .title {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
}

.entry:hover .title,
.entry:focus-visible .title {
  text-decoration: underline;
  text-decoration-color: var(--pn-ink);
  text-underline-offset: 3px;
}

/* The entry as printed: the truth the line above was read from. */
.full {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
  font: 400 var(--pn-text-xs) / 1.45 var(--pn-font-source);
  color: var(--pn-text-muted);
  overflow-wrap: anywhere;
}

.list {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0;
  list-style: none;
}

.row {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  width: 100%;
  min-height: 28px;
  white-space: nowrap;
}

.row .who {
  flex: none;
}

.row .title {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: var(--pn-text-sm);
}

.missing {
  color: var(--pn-warn);
  font: italic 400 var(--pn-text-sm) var(--pn-font);
  cursor: default;
}

/* The sentence and the list disagree on who wrote it: said plainly, with the entries the name does lead. */
.misnamed {
  color: var(--pn-warn);
  font: 400 var(--pn-text-xs) / 1.45 var(--pn-font);
}

.lead {
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
  cursor: pointer;
}

.lead:hover,
.lead:focus-visible {
  text-decoration: underline;
  text-underline-offset: 2px;
}

.def {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}

.term {
  font: 600 var(--pn-text-sm) var(--pn-font-mono);
}

.meaning {
  font: 400 var(--pn-text-read) / 1.35 var(--pn-font-source);
}

.foot {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-3);
  font-size: var(--pn-text-xs);
}

.foot a,
.go {
  color: var(--pn-accent);
}

.out {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--pn-font-mono);
}

.go {
  flex: none;
  margin-left: auto;
  padding: 0;
  border: 0;
  background: none;
  font: 500 var(--pn-text-xs) var(--pn-font);
  cursor: pointer;
}

.flag {
  color: var(--pn-text-faint);
  font-style: italic;
}

@media (prefers-reduced-motion: reduce) {
  .peek {
    animation: none;
  }
}
</style>
