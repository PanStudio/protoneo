<script setup lang="ts">
// The source's notation and terms, as the source states them. Entries come from
// pattern matching, so each one carries the words it was found in and where;
// a symbol defined in several places lists each place.
import { computed } from 'vue'
import NavGroup from '../source/NavGroup.vue'
import VerifyMark from '../record/VerifyMark.vue'
import type { AidsStore } from './aids'
import type { DefinitionAid } from './types'

const props = defineProps<{ aids: AidsStore }>()
const emit = defineEmits<{ span: [spanId: string] }>()

interface Entry {
  key: string
  term: string
  meaning: string
  kind: DefinitionAid['kind']
  described: boolean
  verified: boolean
  places: { spanId: string; page: number | null }[]
}

/** One row per term and meaning, in the order the source first gives them. */
function entries(list: readonly DefinitionAid[]): Entry[] {
  const out = new Map<string, Entry>()
  for (const aid of list) {
    const key = `${aid.term}\u0000${aid.meaning.trim().toLowerCase()}`
    const place = { spanId: aid.citation.span_id, page: aid.citation.page ?? null }
    const known = out.get(key)
    if (known) {
      if (!known.places.some((p) => p.spanId === place.spanId)) known.places.push(place)
      known.verified &&= aid.citation.status === 'verified'
      continue
    }
    out.set(key, {
      key,
      term: aid.term,
      meaning: aid.meaning,
      kind: aid.kind,
      described: aid.citation.origin === 'machine_description',
      verified: aid.citation.status === 'verified',
      places: [place],
    })
  }
  return [...out.values()]
}

const notation = computed(() => entries(props.aids.notation))
const terms = computed(() => entries(props.aids.glossary))
const failed = computed(() => props.aids.status === 'error' || props.aids.status === 'unavailable')
</script>

<template>
  <NavGroup id="notation" label="Notation" :count="aids.status === 'ready' ? notation.length : null">
    <p v-if="aids.status === 'loading' || aids.status === 'idle'" class="pn-nav-none">Finding notation.</p>
    <p v-else-if="aids.status === 'error'" class="pn-nav-none">Could not read the notation: {{ aids.error }} <button type="button" class="place again" @click="aids.load()">Try again</button></p>
    <p v-else-if="failed" class="pn-nav-none">{{ aids.error }}</p>
    <p v-else-if="!notation.length" class="pn-nav-none">No symbol definitions found.</p>
    <div v-for="e in notation" :key="e.key" class="entry">
      <button type="button" class="pn-nav-row def" :data-span-id="e.places[0]?.spanId" @click="e.places[0] && emit('span', e.places[0].spanId)">
        <span class="term">{{ e.term }}</span>
        <span class="meaning" :class="{ described: e.described }" :title="e.described ? 'From a machine description of an equation or figure' : undefined">{{ e.meaning }}</span>
      </button>
      <span class="places">
        <VerifyMark v-if="!e.verified" status="unverified" />
        <button v-for="p in e.places" :key="p.spanId" type="button" class="place pn-num" @click="emit('span', p.spanId)">{{ p.page === null ? 'here' : `p. ${p.page}` }}</button>
      </span>
    </div>
  </NavGroup>
  <NavGroup id="terms" label="Terms" :count="aids.status === 'ready' ? terms.length : null">
    <p v-if="aids.status === 'ready' && !terms.length" class="pn-nav-none">No definitions or abbreviations found.</p>
    <div v-for="e in terms" :key="e.key" class="entry">
      <button type="button" class="pn-nav-row def" :data-span-id="e.places[0]?.spanId" @click="e.places[0] && emit('span', e.places[0].spanId)">
        <span class="term" :class="{ abbr: e.kind === 'abbreviation' }">{{ e.term }}</span>
        <span class="meaning">{{ e.meaning }}</span>
      </button>
      <span class="places">
        <VerifyMark v-if="!e.verified" status="unverified" />
        <button v-for="p in e.places" :key="p.spanId" type="button" class="place pn-num" @click="emit('span', p.spanId)">{{ p.page === null ? 'here' : `p. ${p.page}` }}</button>
      </span>
    </div>
    <details v-if="aids.limitations.length" class="limits">
      <summary>How these lists are made</summary>
      <ul>
        <li v-for="l in aids.limitations" :key="l">{{ l }}</li>
      </ul>
    </details>
  </NavGroup>
</template>

<style scoped>
.entry {
  display: flex;
  flex-direction: column;
}

.def {
  display: grid;
  grid-template-columns: minmax(2.5ch, max-content) minmax(0, 1fr);
  align-items: baseline;
  column-gap: var(--pn-space-2);
  min-height: 0;
  padding-bottom: 2px;
  font-family: var(--pn-font-source);
}

.term {
  font-style: italic;
  font-size: var(--pn-text-md);
  color: var(--pn-text);
}

.term.abbr {
  font-style: normal;
  font-size: var(--pn-text-sm);
  font-weight: 600;
  letter-spacing: 0.02em;
}

.meaning {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
  overflow-wrap: anywhere;
}

.meaning.described {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  border-left: 4px solid transparent;
  border-image: var(--pn-hatch) 1;
  padding-left: var(--pn-space-1);
}

.places {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px var(--pn-space-1);
  padding: 0 var(--pn-space-2) var(--pn-space-1) calc(var(--pn-space-2) + 2px);
}

.place {
  padding: 0 2px;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
  cursor: pointer;
}

.place:hover {
  text-decoration: underline;
}

.again {
  font-family: inherit;
}

.limits {
  padding: var(--pn-space-1) var(--pn-space-2) var(--pn-space-2);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.limits summary {
  cursor: pointer;
  min-height: 32px;
  display: flex;
  align-items: center;
}

.limits ul {
  margin: 0;
  padding-left: var(--pn-space-4);
}
</style>
