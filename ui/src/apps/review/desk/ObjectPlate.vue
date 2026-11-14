<script setup lang="ts">
// The object as the paper prints it, on a scrap of its page: the crop, or the
// table read into cells with the ones the text quotes underlined and marked.
import { computed } from 'vue'
import type { ObjectEntry } from '../../../kernel/source/adapters'
import { captionOf } from '../../../kernel/source/printed'
import { powerParts, type Num, type ReadTable } from './objectRead'

const props = defineProps<{
  object: ObjectEntry
  table: ReadTable | null
  crop: string | null
  /** The crop, not the cells, for a table that has both. */
  printed: boolean
  /** The quoted numbers each cell holds, keyed "row:col". */
  marks: ReadonlyMap<string, Num[]>
  /** The values the reader points at in the text. */
  lit: ReadonlySet<string>
}>()

const caption = computed(() => captionOf(props.object))
const key = (r: number, c: number) => `${r}:${c}`
const litCell = (r: number, c: number) => props.marks.get(key(r, c))?.some((n) => props.lit.has(n.value)) ?? false
const measure = (text: string) => /^[\s∼~≈<>≤≥±+−-]*\d[\d\s.,±%×()/+−-]*$/.test(text)
</script>

<template>
  <figure class="pn-paper plate">
    <img v-if="crop && (printed || !table)" class="crop" :src="crop" :alt="object.caption || object.label" />
    <div v-else-if="table" class="pn-scroll-x sheet" tabindex="0" :aria-label="`${object.label}, as parsed`">
      <table :class="['cells', { headless: !table.head.some(Boolean) }]">
        <thead v-if="table.head.some(Boolean)">
          <tr><th v-for="(h, c) in table.head" :key="c" scope="col">{{ h }}</th></tr>
        </thead>
        <tbody>
          <tr v-for="(row, r) in table.rows" :key="r">
            <td v-for="(cell, c) in row" :key="c" :class="{ name: c === 0, measure: c > 0 && measure(cell), held: marks.has(key(r, c)), lit: litCell(r, c) }">
              <template v-for="(p, i) in powerParts(cell)" :key="i"><template v-if="i % 2">·10<sup>{{ p }}</sup></template><template v-else>{{ p }}</template></template
              ><sup v-if="marks.has(key(r, c))" class="mark">{{ marks.get(key(r, c))!.map((n) => n.mark).join(',') }}</sup>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <figcaption v-if="caption" :class="['caption', { caps: caption.caps }]">{{ caption.text }}</figcaption>
  </figure>
</template>

<style scoped>
/* A scrap of the page: the paper's own ink on its own ground, in either room. */
.plate {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin: 0;
  padding: var(--pn-space-3);
  border-radius: var(--pn-radius-sm);
}

.crop {
  display: block;
  max-width: 100%;
  margin-inline: auto;
}

/* Shade at an edge with more table past it; the covers scroll with the cells and lift off. */
.sheet {
  background:
    linear-gradient(to right, var(--pn-page-ground) 40%, transparent) left / 2rem 100% no-repeat local,
    linear-gradient(to left, var(--pn-page-ground) 40%, transparent) right / 2rem 100% no-repeat local,
    radial-gradient(farthest-side at 0 50%, var(--pn-shade-2), transparent) left / 10px 100% no-repeat scroll,
    radial-gradient(farthest-side at 100% 50%, var(--pn-shade-2), transparent) right / 10px 100% no-repeat scroll;
}

.cells {
  border-collapse: collapse;
  font-size: var(--pn-text-xs);
  line-height: 1.35;
  white-space: nowrap;
}

.cells th,
.cells td {
  padding: 3px var(--pn-space-2);
  text-align: left;
  vertical-align: top;
}

.cells th {
  font-weight: 600;
  white-space: normal;
  min-width: 9ch;
  border-bottom: 1px solid var(--pn-page-ink);
}

.cells tbody tr:first-child td {
  padding-top: var(--pn-space-1);
}

.cells tbody tr:last-child td {
  border-bottom: 1px solid var(--pn-page-ink);
}

/* A row's name wraps, so its numbers stay in view. */
.cells .name {
  min-width: 18ch;
  max-width: 28ch;
  white-space: normal;
}

.cells.headless tbody tr:first-child td {
  border-top: 1px solid var(--pn-page-ink);
}

.cells .measure {
  text-align: right;
}

/* A cell the text quotes: a pencil rule under it and its mark. */
.cells .held {
  text-decoration: underline 1.5px var(--pn-graphite);
  text-underline-offset: 3px;
}

.lit {
  background: var(--pn-page-hl-on);
}

/* The number's tag, boxed in pencil so it never reads as the paper's own footnote. */
.mark {
  margin-left: 2px;
  padding: 0 2px;
  border-radius: 2px;
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
  color: var(--pn-graphite);
  font: 600 0.62em / 1 var(--pn-font);
}

.caption {
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

/* Set in capitals in the paper: small capitals here, as it prints them. */
.caps {
  font-variant-caps: small-caps;
  letter-spacing: 0.02em;
}
</style>
