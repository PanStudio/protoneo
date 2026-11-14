<script setup lang="ts">
// What a careful chair pencils beside an answer before it goes out (spec 09,
// the review of the review). Hints, never blocks: each goes away once the
// words or the score it is about change. Two show; the rest fold.
import { computed, ref } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import type { Hint } from './checks'
import { claimAnchor, useReview } from './context'
import { questionTitle } from './words'

const props = defineProps<{ fieldId: string }>()
const review = useReview()
const record = useRecord()
const hints = computed(() => review?.hints(props.fieldId) ?? [])
const all = ref(false)
const shown = computed(() => (all.value ? hints.value : hints.value.slice(0, 2)))
const listId = computed(() => `ws-notes-${props.fieldId}`)

const KIND: Record<Hint['kind'], string> = { judge: 'Judge', vague: 'Vague', ungrounded: 'Ungrounded', contradiction: 'At odds' }
const otherName = (id: string) => questionTitle(review?.sheet.value?.fields.find((f) => f.fieldId === id)?.question ?? id)

// The judge names the paper's passages by the prompt's labels: s:134 is span 134.
function spanOf(h: Hint): string | null {
  const seq = /^s:(\d+)$/.exec(h.span ?? '')
  return seq ? (record?.spanId?.(Number(seq[1])) ?? null) : null
}
function read(h: Hint, el: EventTarget | null): void {
  const spanId = spanOf(h)
  if (spanId) record?.openCitation({ spanId, eventId: null, quote: h.quote ?? '', status: 'verified' }, el as HTMLElement)
}
</script>

<template>
  <section v-if="hints.length" class="notes" :aria-labelledby="`${listId}-h`">
    <h4 :id="`${listId}-h`">
      <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
      {{ hints.length === 1 ? 'A note before this goes out' : `${hints.length} notes before this goes out` }}
    </h4>
    <ol :id="listId">
      <li v-for="h in shown" :key="h.id" :class="['note', h.kind, { major: h.major }]">
        <p class="what"><span class="kind">{{ KIND[h.kind] }}</span> {{ h.title }}</p>
        <blockquote v-if="h.excerpt" class="excerpt">{{ h.excerpt }}</blockquote>
        <p class="detail">{{ h.detail }}</p>
        <p v-if="h.quote" class="paper"><span>The paper:</span> “{{ h.quote }}”</p>
        <p v-if="spanOf(h) || h.other || h.claim" class="acts">
          <button v-if="spanOf(h)" type="button" @click="read(h, $event.currentTarget)">Read the passage</button>
          <button v-if="h.other" type="button" @click="review?.goToField(h.other)">Go to {{ otherName(h.other) }}</button>
          <button v-if="h.claim" type="button" @click="review?.goTo(claimAnchor(h.claim))">Go to your ruling</button>
        </p>
      </li>
    </ol>
    <button v-if="hints.length > 2" type="button" class="fold" :aria-expanded="all" :aria-controls="listId" @click="all = !all">
      {{ all ? 'Fewer notes' : `${hints.length - 2} more ${hints.length - 2 === 1 ? 'note' : 'notes'}` }}
    </button>
  </section>
</template>

<style scoped>
/* Pencil, not ink: graphite rules and a slanted serif, so a note never reads
   as part of the answer. A major one is ruled in signal. */
.notes {
  display: grid;
  gap: var(--pn-space-2);
  max-width: var(--pn-reading-measure);
}

h4 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: var(--pn-text-muted);
  font: italic 500 var(--pn-text-sm) var(--pn-font-display);
}

ol {
  display: grid;
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.note {
  display: grid;
  gap: 4px;
  padding: 2px 0 2px var(--pn-space-3);
  border-left: 2px dashed var(--pn-graphite);
}

.note.major {
  border-left: 2px solid var(--pn-signal);
}

.what {
  margin: 0;
  font-size: var(--pn-text-sm);
  font-weight: 600;
  line-height: 1.4;
}

.kind {
  margin-right: 6px;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.major .kind {
  color: var(--pn-signal);
}

.excerpt {
  display: -webkit-box;
  margin: 0;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  color: var(--pn-text);
  font: italic var(--pn-text-sm) / 1.5 var(--pn-font-display);
  text-decoration: underline wavy color-mix(in oklch, var(--pn-graphite) 60%, transparent) 1px;
  text-underline-offset: 4px;
}

.detail,
.paper {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.paper span {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.acts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
  margin: 2px 0 0;
}

.acts button,
.fold {
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-ink);
  font: 500 var(--pn-text-xs) var(--pn-font);
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

.fold {
  justify-self: start;
  margin-left: calc(var(--pn-space-3) + 2px);
}

@media print {
  .notes {
    display: none;
  }
}
</style>
