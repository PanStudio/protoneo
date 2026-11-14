<script setup lang="ts">
// Your notes on paper. Mounted at the body only while the browser prints, and
// the print sheet hides everything else, so the page that comes out is the notes
// alone: each quote in the source's own type with its page and span, then the note.
import { computed } from 'vue'
import { printed as asPrinted } from '../source/printed'
import type { NotesDocument } from './export'
import ReadingText from './ReadingText.vue'

const props = defineProps<{ doc: NotesDocument; noun: string; printed: string }>()
// A heading set in capitals prints in small capitals, as the outline shows it.
const heads = computed(() => props.doc.sections.map((s) => asPrinted(s.title)))
// The day as the head prints its own ("13 November 2026"); a note's day is UTC.
const date = (day: string) => new Date(`${day}T12:00:00Z`).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
</script>

<template>
  <article class="pn-notes-print" aria-hidden="true">
    <header class="np-head">
      <p class="np-kicker">Your notes · private to you</p>
      <h1>{{ doc.title }}</h1>
      <p class="np-meta">{{ doc.count }}, printed {{ printed }}. Quotes cite the page and the {{ noun }}'s span number (s:NNN).</p>
    </header>
    <section v-for="(s, at) in doc.sections" :key="at" class="np-section">
      <component :is="s.level > 1 ? 'h3' : 'h2'" :class="{ 'np-caps': heads[at]?.caps }">{{ heads[at]?.text ?? s.title }}</component>
      <div v-for="(n, i) in s.items" :key="i" class="np-note">
        <blockquote v-if="n.quote">
          <p>{{ n.quote }}</p>
          <cite>{{ n.cite ?? 'no span' }}<span v-if="n.unchecked" class="np-flag"> · these words were not found in the {{ noun }}</span></cite>
        </blockquote>
        <p v-else-if="n.cite" class="np-on">On {{ n.cite }}</p>
        <ReadingText class="np-body" :text="n.body" />
        <p class="np-when">Noted {{ date(n.noted) }}<template v-if="n.edited">, edited {{ date(n.edited) }}</template></p>
      </div>
    </section>
  </article>
</template>

<style>
/* Not scoped: the sheet has to reach the body to hide the app around the notes. */
.pn-notes-print {
  display: none;
}

@media print {
  @page {
    margin: 18mm 20mm;
  }

  html.pn-print-notes,
  html.pn-print-notes body {
    background: none !important;
  }

  html.pn-print-notes body > :not(.pn-notes-print) {
    display: none !important;
  }

  /* Paper is light whatever the screen's theme. */
  html.pn-print-notes .pn-notes-print {
    display: block;
    color-scheme: light;
    color: var(--pn-text);
    font-family: var(--pn-font-read);
    font-size: 11pt;
    line-height: 1.5;
  }

  .pn-notes-print .np-head {
    padding-bottom: 10pt;
    margin-bottom: 14pt;
    border-bottom: 1.5pt solid var(--pn-text);
  }

  .pn-notes-print .np-kicker,
  .pn-notes-print .np-meta,
  .pn-notes-print cite,
  .pn-notes-print .np-on,
  .pn-notes-print .np-when {
    font-family: var(--pn-font-mono);
    font-size: 8pt;
    color: var(--pn-text-muted);
    letter-spacing: 0.02em;
  }

  .pn-notes-print .np-kicker {
    margin: 0 0 4pt;
    text-transform: uppercase;
    letter-spacing: 0.08em;
  }

  .pn-notes-print h1 {
    margin: 0 0 6pt;
    font-family: var(--pn-font-display);
    font-size: 20pt;
    line-height: 1.2;
    text-wrap: balance;
  }

  .pn-notes-print .np-meta {
    margin: 0;
  }

  .pn-notes-print h2 {
    margin: 16pt 0 6pt;
    font-family: var(--pn-font-display);
    font-size: 13pt;
    break-after: avoid;
  }

  /* A section under one: smaller, in the reading face, as the paper sets its subheads. */
  .pn-notes-print h3 {
    margin: 12pt 0 4pt;
    font-family: var(--pn-font-source);
    font-size: 11pt;
    font-style: italic;
    font-weight: 400;
    break-after: avoid;
  }

  .pn-notes-print h2 + h3 {
    margin-top: 6pt;
  }

  .pn-notes-print .np-caps {
    font-variant-caps: small-caps;
    font-style: normal;
    letter-spacing: 0.02em;
  }

  .pn-notes-print .np-note {
    padding: 8pt 0;
    border-top: 0.5pt solid var(--pn-border-strong);
    break-inside: avoid;
  }

  .pn-notes-print :is(h2, h3) + .np-note {
    border-top: 0;
  }

  .pn-notes-print blockquote {
    margin: 0 0 6pt;
    padding-left: 10pt;
    border-left: 2pt solid var(--pn-border-strong);
  }

  .pn-notes-print blockquote p {
    margin: 0 0 3pt;
    font-family: var(--pn-font-source);
    font-style: italic;
    white-space: pre-line;
  }

  .pn-notes-print cite {
    font-style: normal;
  }

  .pn-notes-print .np-flag {
    font-weight: 600;
    color: var(--pn-text);
  }

  .pn-notes-print .np-on {
    margin: 0 0 4pt;
  }

  .pn-notes-print .np-body {
    margin: 0 0 4pt;
    white-space: pre-wrap;
  }

  .pn-notes-print .np-when {
    margin: 0;
  }
}
</style>
