<script setup lang="ts">
// The passage in hand as the page gives it: where it sits and its words, on a
// slip of the paper. A figure in hand is the reading model's account of the
// image, so it is signed and set as a machine's words, never as the paper's.
import { computed } from 'vue'
import type { HeadingEntry, Span } from '../../../kernel/source/adapters'
import type { PassageSelection } from '../../../kernel/source/layers'
import { describedAs, descriptionText, sectionPaths } from '../../../kernel/source/navigator'
import { readable } from '../../../kernel/source/printed'

const props = defineProps<{
  passage: PassageSelection
  spans: readonly Span[]
  /** The paper's title, which the parser files top-level passages under; it is not a section. */
  title?: string | null
  /** The outline, which names the sections; without it, the parse's own section path. */
  outline?: readonly HeadingEntry[]
}>()

const first = computed(() => props.spans.find((s) => s.spanId === props.passage.spanIds[0]) ?? null)
const described = computed(() => (props.passage.quote ? null : describedAs(first.value)))
const words = computed(() =>
  described.value ? descriptionText(first.value) : readable((props.passage.quote ?? first.value?.text ?? '').replace(/^#+\s+/, '')),
)
const page = computed(() => props.passage.page ?? first.value?.locator.page ?? null)
const plain = (text: string) => text.replace(/\s+/g, ' ').trim().toLowerCase()
const paths = computed(() => (props.outline?.length ? sectionPaths(props.outline, props.spans, props.title ?? null) : null))
/** The section path, less the paper title and, for a heading, the heading the words already show. */
const section = computed(() => {
  const skip = new Set([plain(props.title ?? ''), plain(words.value)])
  const path = first.value ? (paths.value?.get(first.value.spanId) ?? first.value.locator.sectionPath) : []
  return path.filter((part) => !skip.has(plain(part))).join(' / ')
})
</script>

<template>
  <section v-if="words" :class="['head', described ? 'pn-pencil' : 'pn-paper']">
    <p class="where">
      <span :class="['pn-sign', described ? 'pn-sign--pencil' : 'pn-sign--paper']" aria-hidden="true" />
      <span class="by">{{ described === 'figure' ? 'Figure, as described' : described ? 'Equation, as described' : 'Paper' }}</span>
      <span v-if="page !== null" class="loc">p. {{ page }}</span>
      <span v-if="section" class="sec">{{ section }}</span>
    </p>
    <blockquote v-if="!described" class="quote" data-peekable>{{ words }}</blockquote>
    <template v-else>
      <p class="quote machine">{{ words }}</p>
      <p class="hint">A model wrote this from the image. It is not text from the paper.</p>
    </template>
  </section>
  <p v-else class="where">This text sits outside every parsed span.</p>
</template>

<style scoped>
/* The passage in hand is the paper itself: a slip of the page, light in either theme. */
.head {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-4);
}

.head.pn-paper {
  color-scheme: light;
}

.head.pn-pencil {
  padding-left: calc(var(--pn-edge) + var(--pn-space-4));
}

.quote {
  margin: 0;
  max-height: 13.5em;
  overflow-y: auto;
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-read);
  line-height: 1.6;
  overflow-wrap: anywhere;
}

/* A machine writes in the grotesk, in lead. */
.quote.machine {
  font-family: var(--pn-font);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  color: var(--pn-pencil-text);
}

.where {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px var(--pn-space-2);
  color: var(--pn-text-faint);
  font: 400 var(--pn-text-xs) var(--pn-font);
  overflow-wrap: anywhere;
}

.by {
  color: var(--pn-text-muted);
  font-weight: 550;
}

.loc {
  font: 400 12px var(--pn-font-mono);
}

.sec {
  flex-basis: 100%;
}

.hint {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}
</style>
