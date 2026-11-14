<script setup lang="ts">
// What a passage leans on, for a reader without a pointer: the works it cites,
// each in one line, and the terms it uses that the paper defines. These are the
// lists the peek reads; a marker that names no entry says so.
import { computed } from 'vue'
import type { ReferenceEntry } from '../source/adapters'
import { useSourceStore } from '../stores/source'
import { useAidsStore } from './aids'
import { aidsIn, misnamed, namedBefore, referenceLines, termsOf, type Misnamed, type ReferenceLine } from './peek'
import type { DefinitionAid } from './types'

const props = defineProps<{ text: string; sourceId: string }>()
const emit = defineEmits<{ reference: [entry: ReferenceEntry]; span: [spanId: string, quote: string | null] }>()

const store = computed(() => useSourceStore(props.sourceId))
const aids = computed(() => useAidsStore(props.sourceId))
const terms = computed(() => termsOf([...aids.value.notation, ...aids.value.glossary]))
const lines = computed(() => referenceLines(store.value.structure.references))
const byNumber = computed(() => new Map(store.value.structure.references.filter((r) => r.number != null).map((r) => [r.number!, r])))
const found = computed(() => aidsIn(props.text, terms.value))

const cites = computed(() => {
  const out = new Map<number, { n: number; entry: ReferenceEntry | null; line: ReferenceLine | null; wrong: Misnamed | null }>()
  for (const f of found.value) {
    if (!('numbers' in f)) continue
    const wrong = misnamed(namedBefore(props.text.slice(0, f.start)), f.numbers.map((n) => byNumber.value.get(n) ?? null), lines.value)
    for (const n of f.numbers) {
      const entry = byNumber.value.get(n) ?? null
      const row = out.get(n) ?? { n, entry, line: entry ? (lines.value.get(entry) ?? null) : null, wrong: null }
      row.wrong ??= wrong
      out.set(n, row)
    }
  }
  return [...out.values()]
})
const defined = computed(() => {
  const seen = new Map<string, DefinitionAid>()
  for (const f of found.value) if ('aid' in f && !seen.has(f.aid.term)) seen.set(f.aid.term, f.aid)
  return [...seen.values()]
})
const credit = (line: ReferenceLine) => [line.who, line.year].filter(Boolean).join(' ')
</script>

<template>
  <section v-if="cites.length || defined.length" class="aids" aria-label="What it cites and defines">
    <template v-if="cites.length">
      <h3 class="pn-label">Cites <span class="n">{{ cites.length }}</span></h3>
      <ul class="rows">
        <li v-for="c in cites" :key="c.n">
          <button v-if="c.entry && c.line" type="button" class="row" :title="c.entry.text" @click="emit('reference', c.entry)">
            <span class="tag">[{{ c.n }}]</span>
            <span v-if="credit(c.line)" class="who">{{ credit(c.line) }}</span>
            <span class="title">{{ c.line.title }}</span>
          </button>
          <p v-else class="row out">
            <span class="tag">[{{ c.n }}]</span>
            <span class="title">Not in the reference list</span>
          </p>
          <p v-if="c.wrong" class="misnamed">
            The text names {{ c.wrong.name }} here, but [{{ c.n }}] is not by {{ c.wrong.name }}. {{ c.wrong.name }} is first author of
            <template v-for="(e, i) in c.wrong.leads" :key="e.number ?? i"><template v-if="i">{{ i === c.wrong.leads.length - 1 ? ' and ' : ', ' }}</template><button type="button" class="lead" @click="emit('reference', e)">[{{ e.number }}]</button></template>.
          </p>
        </li>
      </ul>
    </template>
    <template v-if="defined.length">
      <h3 class="pn-label">Terms the paper defines <span class="n">{{ defined.length }}</span></h3>
      <ul class="rows">
        <li v-for="a in defined" :key="a.term">
          <button type="button" class="row" @click="emit('span', a.citation.span_id, a.citation.quote)">
            <span class="tag">{{ a.term }}</span>
            <span class="title plain">{{ a.meaning }}</span>
          </button>
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
.aids {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding-top: var(--pn-space-2);
}

.pn-label {
  display: flex;
  align-items: center;
  gap: var(--pn-space-1);
  margin: var(--pn-space-1) 0 0;
  color: var(--pn-text);
}

.n {
  color: var(--pn-text-faint);
  font: 400 12px var(--pn-font-mono);
}

.rows {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0;
  list-style: none;
}

/* One line each: the number, who and when, then the title as far as it fits. */
.row {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  width: 100%;
  min-width: 0;
  margin: 0;
  padding: 3px var(--pn-space-2);
  border: 0;
  border-radius: var(--pn-radius-sm);
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.45 var(--pn-font);
  text-align: left;
  white-space: nowrap;
}

button.row {
  cursor: pointer;
}

button.row:hover {
  background: var(--pn-desk-hover);
}

button.row:focus-visible {
  outline: var(--pn-focus-ring);
  outline-offset: -2px;
}

.tag {
  flex: none;
  min-width: 3ch;
  color: var(--pn-text-muted);
  font: 400 12px var(--pn-font-mono);
}

.who {
  flex: none;
  max-width: 40%;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--pn-text-muted);
  font-weight: 550;
}

.title {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  font-family: var(--pn-font-source);
  font-style: italic;
}

.title.plain {
  font-family: var(--pn-font);
  font-style: normal;
}

.out .title {
  color: var(--pn-warn);
  font-family: var(--pn-font);
  font-style: normal;
}

.misnamed {
  margin: 0;
  padding: 0 var(--pn-space-2) 3px calc(3ch + var(--pn-space-4));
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
</style>
